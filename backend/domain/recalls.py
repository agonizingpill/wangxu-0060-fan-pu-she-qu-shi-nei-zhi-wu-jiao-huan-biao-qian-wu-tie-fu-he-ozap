"""Warehouse recall of reference samples from a withdrawn reference sheet.

Recalling marks samples as unusable without deleting their collector, capture
time or readings. The QDA rule then trains on the remaining active samples and
its digest changes, so assessments scored under the old rule are voided.
"""
from pydantic import BaseModel, Field

from core.errors import DomainError
from domain.origins import CODE
from domain.shape_readings import get as get_reference


class Recall(BaseModel):
    recall: str = Field(pattern=CODE)
    reason: str = Field(min_length=3, max_length=300)
    refs: list[str] = Field(min_length=1, max_length=500)


def create(conn, body, actor):
    unique_refs = list(dict.fromkeys(body.refs))
    if len(unique_refs) != len(body.refs):
        raise DomainError(409, "A reference sample can only be recalled once per recall sheet")
    targets = []
    for ref in unique_refs:
        row = get_reference(conn, ref, lock=True)
        if row is None:
            raise DomainError(404, f"Reference sample {ref} not found")
        if row["status"] == "recalled":
            raise DomainError(409, f"Reference sample {ref} is already recalled")
        targets.append(row)
    record = conn.execute(
        "INSERT INTO reference_recalls(recall,reason,recalled_by) VALUES(%s,%s,%s) RETURNING *",
        (body.recall, body.reason, actor),
    ).fetchone()
    conn.executemany(
        "INSERT INTO reference_recall_rows(recall,ref) VALUES(%s,%s)",
        [(body.recall, row["ref"]) for row in targets],
    )
    conn.executemany(
        "UPDATE reference_shapes SET status='recalled' WHERE ref=%s",
        [(row["ref"],) for row in targets],
    )
    return detail(conn, body.recall)


def detail(conn, recall):
    header = conn.execute(
        "SELECT * FROM reference_recalls WHERE recall=%s", (recall,),
    ).fetchone()
    if header is None:
        raise DomainError(404, "Reference recall not found")
    rows = conn.execute(
        "SELECT r.* FROM reference_shapes r "
        "JOIN reference_recall_rows rr ON rr.ref=r.ref "
        "WHERE rr.recall=%s ORDER BY r.ref",
        (recall,),
    ).fetchall()
    return dict(header, refs=rows)
