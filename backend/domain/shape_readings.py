"""Non-destructive observable plant shape measurements and reference labels."""
from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from domain.origins import CODE, GrowthForm

Fraction = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
METRICS = ("leaflet_ratio", "thickness", "edge_variation")
ReferenceStatus = Literal["active", "recalled"]


class Descriptor(BaseModel):
    leaflet_ratio: Fraction
    thickness: Fraction
    edge_variation: Fraction


class Reference(Descriptor):
    ref: str = Field(pattern=CODE)
    growth_form: GrowthForm
    # Every reference sample must name who collected it and when. Samples taken
    # after a repotting can later be recalled without losing their readings.
    collector: str = Field(min_length=1, max_length=60)
    captured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


def vector(row):
    return [row[name] for name in METRICS]


def add(conn, row):
    return conn.execute(
        "INSERT INTO reference_shapes"
        "(ref,growth_form,leaflet_ratio,thickness,edge_variation,collector,captured_at) "
        "VALUES(%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (row.ref, row.growth_form, row.leaflet_ratio, row.thickness, row.edge_variation,
         row.collector, row.captured_at),
    ).fetchone()


def samples(conn, *, include_recalled=False):
    sql = "SELECT * FROM reference_shapes"
    if not include_recalled:
        sql += " WHERE status='active'"
    return conn.execute(sql + " ORDER BY ref").fetchall()


def get(conn, ref, *, lock=False):
    row = conn.execute(
        "SELECT * FROM reference_shapes WHERE ref=%s" + (" FOR UPDATE" if lock else ""), (ref,),
    ).fetchone()
    return row
