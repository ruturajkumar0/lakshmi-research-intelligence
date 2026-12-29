"""Bibliometric analytics and VOSviewer/CSV export routes."""
from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..providers import openalex
from ..services.analytics import compute_bibliometrics, export_vosviewer_csv

router = APIRouter(prefix="/api/v1/analytics", tags=["Bibliometric Analytics"])


@router.get("/bibliometrics")
async def get_bibliometrics(
    q: str = Query("", description="Topic or search query"),
    year_from: int | None = None,
    year_to: int | None = None,
    is_oa: bool | None = None,
    country_code: str | None = None,
    sample_size: int = Query(40, ge=10, le=100),
    db: Session = Depends(get_db),
):
    filters = {
        k: v
        for k, v in {
            "year_from": year_from,
            "year_to": year_to,
            "is_oa": is_oa,
            "country_code": country_code,
        }.items()
        if v is not None and v != ""
    }
    return await compute_bibliometrics(db, query=q, filters=filters, sample_size=sample_size)


@router.get("/export/vosviewer")
async def export_vosviewer(
    q: str = Query(...),
    year_from: int | None = None,
    year_to: int | None = None,
    per_page: int = Query(50, ge=10, le=100),
    db: Session = Depends(get_db),
):
    filters = {k: v for k, v in {"year_from": year_from, "year_to": year_to}.items() if v is not None}
    res = await openalex.search_works(db, query=q, filters=filters, sort="cited_by_count:desc", page=1, per_page=per_page)
    csv_text = export_vosviewer_csv(res.get("results", []))
    return PlainTextResponse(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="lri_vosviewer_corpus.csv"'},
    )
