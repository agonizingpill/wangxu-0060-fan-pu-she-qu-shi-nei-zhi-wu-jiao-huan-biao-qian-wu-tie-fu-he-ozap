"""Per-pot re-review after the morning reference sheet was withdrawn.

Every review starts from an existing label alert and reads the pot by its pot
code. Signing evidence may only use active (non-recalled) reference samples; a
growth form with fewer than eight clean samples forces the pot to retest.
Already-signed corrections keep their original conclusion, while assessments
scored under an older reference rule are void and re-evaluated here. A repeated
review or retest retry never produces a second processing record.
"""
from collections import Counter

from pydantic import BaseModel, Field
from psycopg.types.json import Jsonb

from core.errors import DomainError
from domain import alerts, origins, shape_classifier, shape_readings

MIN_SUPPORT = 8


class RetestRetry(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


def _latest_alert(conn, pot):
    # Prefer the still-open alert; a pot can keep replaced alerts from earlier
    # signed corrections, but only an open alert can drive a new decision.
    return conn.execute(
        "SELECT * FROM label_alerts WHERE pot=%s "
        "ORDER BY (status='open') DESC, code DESC LIMIT 1", (pot,),
    ).fetchone()


def _signed_line(conn, alert_code):
    return conn.execute(
        "SELECT bul.*, bu.act_ref, bu.signed_at FROM board_update_lines bul "
        "JOIN board_updates bu ON bu.seq=bul.board WHERE bul.alert=%s",
        (alert_code,),
    ).fetchone()


def _store(conn, pot, alert_code, outcome, options, digest, count, reviewer):
    # UPSERT keeps exactly one review record per pot+alert: re-reviewing updates
    # the same row instead of stacking a second processing record.
    return conn.execute(
        "INSERT INTO pot_reviews(pot,alert,outcome,options,sample_hash,reference_count,reviewed_by) "
        "VALUES(%s,%s,%s,%s,%s,%s,%s) "
        "ON CONFLICT (pot,alert) DO UPDATE SET outcome=EXCLUDED.outcome, options=EXCLUDED.options, "
        "sample_hash=EXCLUDED.sample_hash, reference_count=EXCLUDED.reference_count, "
        "reviewed_by=EXCLUDED.reviewed_by, reviewed_at=now() RETURNING *",
        (pot, alert_code, outcome, Jsonb(options) if options is not None else None,
         digest, count, reviewer),
    ).fetchone()


def review_pot(conn, pot, reviewer):
    planted = origins.pot(conn, pot, lock=True)
    latest = _latest_alert(conn, pot)
    if latest is None:
        raise DomainError(404, "No label alert exists for this pot; nothing to review")
    alert = alerts.get(conn, latest["code"])
    family = origins.get(conn, planted["origin"])
    expected_form = family["growth_form"]

    signed = _signed_line(conn, alert["code"])
    if signed is not None:
        # An already-signed correction keeps its original conclusion even after
        # the reference rule changes; we only re-anchor the review record to it.
        old = conn.execute(
            "SELECT options,sample_hash,captures FROM shape_assessments WHERE id=%s",
            (signed["assessment"],),
        ).fetchone()
        return _store(conn, pot, alert["code"], "correction_signed", old["options"],
                      old["sample_hash"], old["captures"], reviewer)

    active = shape_readings.samples(conn)
    support = Counter(row["growth_form"] for row in active)
    digest = shape_classifier.rule_hash(active)
    if support[expected_form] < MIN_SUPPORT:
        reason = (f"Only {support[expected_form]} active {expected_form} references remain; "
                  f"at least {MIN_SUPPORT} clean samples are required")
        conn.execute(
            "INSERT INTO retest_requests(pot,reason,requested_by) VALUES(%s,%s,%s) "
            "ON CONFLICT (pot) DO UPDATE SET reason=EXCLUDED.reason, "
            "requested_by=EXCLUDED.requested_by, requested_at=now()",
            (pot, reason, reviewer),
        )
        return _store(conn, pot, alert["code"], "retest", None, digest, len(active), reviewer)

    ranked, digest = shape_classifier.explain(alert, active)
    top = ranked[0]
    if top["form"] != expected_form or top["probability"] < .70:
        reason = (f"Clean references classify this pot as {top['form']} "
                  f"({top['probability']}); lineage requires {expected_form} at >=0.70")
        conn.execute(
            "INSERT INTO retest_requests(pot,reason,requested_by) VALUES(%s,%s,%s) "
            "ON CONFLICT (pot) DO UPDATE SET reason=EXCLUDED.reason, "
            "requested_by=EXCLUDED.requested_by, requested_at=now()",
            (pot, reason, reviewer),
        )
        return _store(conn, pot, alert["code"], "retest", ranked, digest, len(active), reviewer)

    return _store(conn, pot, alert["code"], "correction_signed", ranked, digest, len(active), reviewer)


def retry_retest(conn, pot, body, actor):
    origins.pot(conn, pot)
    review = conn.execute(
        "SELECT * FROM pot_reviews WHERE pot=%s ORDER BY reviewed_at DESC, id DESC LIMIT 1", (pot,),
    ).fetchone()
    if review is None or review["outcome"] != "retest":
        raise DomainError(409, "Pot is not awaiting retest; no retry can be accepted")
    # Backfill submissions update the single retest row in place.
    return conn.execute(
        "INSERT INTO retest_requests(pot,reason,requested_by) VALUES(%s,%s,%s) "
        "ON CONFLICT (pot) DO UPDATE SET reason=EXCLUDED.reason, "
        "requested_by=EXCLUDED.requested_by, requested_at=now() RETURNING *",
        (pot, body.reason, actor),
    ).fetchone()


def list_for_pot(conn, pot):
    origins.pot(conn, pot)
    return conn.execute(
        "SELECT * FROM pot_reviews WHERE pot=%s ORDER BY id", (pot,),
    ).fetchall()


def get(conn, ident):
    row = conn.execute("SELECT * FROM pot_reviews WHERE id=%s", (ident,)).fetchone()
    if row is None:
        raise DomainError(404, "Pot review not found")
    return row
