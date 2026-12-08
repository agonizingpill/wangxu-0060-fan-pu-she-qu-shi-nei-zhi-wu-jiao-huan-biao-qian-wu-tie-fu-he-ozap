"""Recall reference samples and review each pot from its existing alert."""
from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain import recalls, reviews, shape_readings

router = APIRouter(tags=["Reference review"])


@router.post("/reference-recalls", status_code=201)
def recall_reference(body: recalls.Recall, actor=Depends(allow("admin"))):
    with transaction() as conn:
        return recalls.create(conn, body, actor["username"])


@router.get("/reference-recalls/{recall}")
def recall_detail(recall: str, _user=Depends(allow())):
    with transaction() as conn:
        return recalls.detail(conn, recall)


@router.get("/shape-references")
def list_references(include_recalled: bool = False, _user=Depends(allow())):
    with transaction() as conn:
        return shape_readings.samples(conn, include_recalled=include_recalled)


@router.post("/pots/{pot}/review", status_code=201)
def review_pot(pot: str, actor=Depends(allow("admin"))):
    with transaction() as conn:
        return reviews.review_pot(conn, pot, actor["username"])


@router.get("/pots/{pot}/reviews")
def pot_reviews(pot: str, _user=Depends(allow())):
    with transaction() as conn:
        return reviews.list_for_pot(conn, pot)


@router.get("/pot-reviews/{ident}")
def review_detail(ident: int, _user=Depends(allow())):
    with transaction() as conn:
        return reviews.get(conn, ident)


@router.post("/pots/{pot}/retest-retry", status_code=202)
def retest_retry(pot: str, body: reviews.RetestRetry, actor=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return reviews.retry_retest(conn, pot, body, actor["username"])
