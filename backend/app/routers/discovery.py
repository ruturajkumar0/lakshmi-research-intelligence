"""Discovery API routes: OpenAlex works, entities, citations, federated search, and exports."""
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import SearchHistory, User
from ..providers import openalex, secondary
from ..security import get_optional_user
from ..services.analytics import export_works_csv
from ..services import search_engine

router = APIRouter(prefix="/api/v1/discovery", tags=["Discovery"])


def _build_filters(
    year_from: int | None,
    year_to: int | None,
    is_oa: bool | None,
    has_fulltext: bool | None,
    oa_status: str | None,
    work_type: str | None,
    min_citations: int | None,
    author_id: str | None,
    source_id: str | None,
    institution_id: str | None,
    topic_id: str | None,
    publisher_id: str | None,
    funder_id: str | None,
    country_code: str | None,
    language: str | None,
) -> dict[str, Any]:
    raw = {
        "year_from": year_from,
        "year_to": year_to,
        "is_oa": is_oa,
        "has_fulltext": has_fulltext,
        "oa_status": oa_status,
        "work_type": work_type,
        "min_citations": min_citations,
        "author_id": author_id,
        "source_id": source_id,
        "institution_id": institution_id,
        "topic_id": topic_id,
        "publisher_id": publisher_id,
        "funder_id": funder_id,
        "country_code": country_code,
        "language": language,
    }
    return {k: v for k, v in raw.items() if v is not None and v != ""}


@router.get("/works")
async def search_works(
    q: str = Query("", description="Search query"),
    scope: str = Query("all", pattern="^(all|title|abstract|title_and_abstract|fulltext_indexed|doi)$"),
    sort: str = Query("hybrid"),
    page: int = Query(1, ge=1, le=500),
    per_page: int = Query(20, ge=1, le=100),
    year_from: int | None = None,
    year_to: int | None = None,
    is_oa: bool | None = None,
    has_fulltext: bool | None = None,
    oa_status: str | None = None,
    work_type: str | None = None,
    min_citations: int | None = None,
    author_id: str | None = None,
    source_id: str | None = None,
    institution_id: str | None = None,
    topic_id: str | None = None,
    publisher_id: str | None = None,
    funder_id: str | None = None,
    country_code: str | None = None,
    language: str | None = None,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    filters = _build_filters(
        year_from, year_to, is_oa, has_fulltext, oa_status, work_type,
        min_citations, author_id, source_id, institution_id, topic_id,
        publisher_id, funder_id, country_code, language,
    )
    res = await search_engine.hybrid_search(
        db, raw_query=q, search_scope=scope, filters=filters, sort=sort, page=page, per_page=per_page
    )
    if user and (q.strip() or filters):
        db.add(SearchHistory(
            user_id=user.id,
            query_text=q or "(filtered search)",
            entity_type="works",
            search_scope=scope,
            filters_json=filters,
            result_count=res.get("total", 0),
            provider="openalex",
        ))
        db.commit()
    return res


@router.get("/works/export/csv")
async def export_works(
    q: str = "",
    scope: str = "all",
    sort: str = "cited_by_count:desc",
    per_page: int = Query(50, ge=1, le=100),
    year_from: int | None = None,
    year_to: int | None = None,
    is_oa: bool | None = None,
    db: Session = Depends(get_db),
):
    filters = {k: v for k, v in {"year_from": year_from, "year_to": year_to, "is_oa": is_oa}.items() if v is not None}
    res = await openalex.search_works(db, query=q, search_scope=scope, filters=filters, sort=sort, page=1, per_page=per_page)
    csv_text = export_works_csv(res.get("results", []))
    return PlainTextResponse(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="lri_works_export.csv"'},
    )


@router.get("/autocomplete")
async def autocomplete_search(q: str = Query(..., min_length=2, max_length=200), db: Session = Depends(get_db)):
    return await openalex.autocomplete(db, q)


@router.get("/suggestions")
async def empty_query_suggestions(
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    recent: list[str] = []
    if user:
        rows = (
            db.query(SearchHistory)
            .filter(SearchHistory.user_id == user.id)
            .order_by(SearchHistory.created_at.desc())
            .limit(5)
            .all()
        )
        recent = list(dict.fromkeys(r.query_text for r in rows if r.query_text and r.query_text != "(filtered search)"))

    topics_res = await openalex.search_entities(db, entity_type="topics", sort="cited_by_count:desc", page=1, per_page=6)
    trending_topics = [t["display_name"] for t in (topics_res.get("results") or []) if t.get("display_name")]
    return {"recent_queries": recent, "trending_topics": trending_topics}


@router.get("/search/analytics")
def search_analytics():
    return search_engine.get_search_analytics()


@router.get("/works/{work_id:path}")
async def get_work_detail(work_id: str, db: Session = Depends(get_db)):
    try:
        work = await openalex.get_work(db, work_id)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=f"Work not found: {exc}") from exc

    # Fetch citing works (top 10) for citation network
    citing = await openalex.search_works(db, filters={"cites": work["id"]}, sort="cited_by_count:desc", page=1, per_page=10)
    return {
        "work": work,
        "citing_works": citing.get("results", []),
        "citing_total": citing.get("total", 0),
    }


@router.get("/entities/{entity_type}")
async def search_entities(
    entity_type: str,
    q: str = "",
    country_code: str | None = None,
    sort: str = "cited_by_count:desc",
    page: int = Query(1, ge=1, le=200),
    per_page: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
):
    try:
        return await openalex.search_entities(
            db, entity_type=entity_type, query=q, country_code=country_code, sort=sort, page=page, per_page=per_page
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/entities/{entity_type}/{entity_id}")
async def get_entity_detail(entity_type: str, entity_id: str, db: Session = Depends(get_db)):
    try:
        entity = await openalex.get_entity(db, entity_type, entity_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=404, detail=f"Entity not found: {exc}") from exc

    filter_map = {
        "authors": {"author_id": entity["id"]},
        "sources": {"source_id": entity["id"]},
        "institutions": {"institution_id": entity["id"]},
        "topics": {"topic_id": entity["id"]},
        "publishers": {"publisher_id": entity["id"]},
        "funders": {"funder_id": entity["id"]},
    }
    works = await openalex.search_works(db, filters=filter_map[entity_type], sort="cited_by_count:desc", page=1, per_page=10)
    return {"entity": entity, "top_works": works.get("results", []), "works_total": works.get("total", 0)}


@router.get("/federated")
async def federated_search(
    q: str = Query(..., min_length=2),
    providers: str = Query("openalex,europepmc,crossref,pubmed,datacite"),
    per_provider: int = Query(8, ge=1, le=25),
    db: Session = Depends(get_db),
):
    prov_list = [p.strip().lower() for p in providers.split(",") if p.strip()]
    return await secondary.federated_search(db, query=q, providers=prov_list, per_provider=per_provider)


@router.get("/enrich/unpaywall/{doi:path}")
async def enrich_unpaywall(doi: str, db: Session = Depends(get_db)):
    try:
        return await secondary.lookup_unpaywall(db, doi)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=f"Unpaywall lookup failed: {exc}") from exc


@router.get("/enrich/orcid/{orcid_id}")
async def enrich_orcid(orcid_id: str, db: Session = Depends(get_db)):
    try:
        return await secondary.lookup_orcid(db, orcid_id)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=f"ORCID lookup failed: {exc}") from exc


@router.get("/enrich/ror")
async def enrich_ror(q: str = Query(..., min_length=2), db: Session = Depends(get_db)):
    return await secondary.search_ror(db, q)
