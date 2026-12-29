"""OpenAlex API adapter with full entity, search-scope, citation, and group_by support."""
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from ..config import get_settings
from .base import (
    fetch_json_with_retry,
    get_cached_response,
    make_cache_key,
    normalize_doi,
    reconstruct_abstract,
    set_cached_response,
)

settings = get_settings()
OPENALEX_BASE = "https://api.openalex.org"

WORK_SELECT_FIELDS = ",".join([
    "id",
    "doi",
    "title",
    "display_name",
    "publication_year",
    "publication_date",
    "type",
    "cited_by_count",
    "is_retracted",
    "open_access",
    "has_fulltext",
    "primary_location",
    "primary_topic",
    "topics",
    "keywords",
    "authorships",
    "abstract_inverted_index",
    "biblio",
    "counts_by_year",
    "referenced_works_count",
])


def _short_id(oa_id: str | None) -> str:
    if not oa_id:
        return ""
    return oa_id.rstrip("/").split("/")[-1]


def _base_params() -> dict[str, Any]:
    params: dict[str, Any] = {}
    if settings.openalex_api_key:
        params["api_key"] = settings.openalex_api_key
    elif settings.openalex_email:
        params["mailto"] = settings.openalex_email
    return params


def normalize_openalex_work(raw: dict[str, Any], search_scope: str = "all") -> dict[str, Any]:
    """Normalize an OpenAlex Work object into LRI's canonical schema with provenance."""
    oa = raw.get("open_access") or {}
    primary_loc = raw.get("primary_location") or {}
    source = primary_loc.get("source") or {}
    primary_topic = raw.get("primary_topic") or {}
    abstract = reconstruct_abstract(raw.get("abstract_inverted_index"))
    doi = normalize_doi(raw.get("doi"))

    authors = []
    for auth in (raw.get("authorships") or [])[:15]:
        a_obj = auth.get("author") or {}
        insts = [
            {
                "id": _short_id(inst.get("id")),
                "display_name": inst.get("display_name"),
                "country_code": inst.get("country_code"),
                "ror": inst.get("ror"),
            }
            for inst in (auth.get("institutions") or [])
        ]
        authors.append({
            "id": _short_id(a_obj.get("id")),
            "display_name": a_obj.get("display_name") or auth.get("raw_author_name") or "Unknown",
            "orcid": a_obj.get("orcid"),
            "position": auth.get("author_position"),
            "institutions": insts,
        })

    has_fulltext = bool(raw.get("has_fulltext"))
    return {
        "id": _short_id(raw.get("id")),
        "openalex_url": raw.get("id"),
        "doi": doi,
        "doi_url": f"https://doi.org/{doi}" if doi else None,
        "title": raw.get("title") or raw.get("display_name") or "Untitled work",
        "abstract": abstract,
        "has_abstract": bool(abstract),
        "has_fulltext": has_fulltext,
        "search_scope": search_scope,
        "text_availability_label": (
            "Full-Text Indexed & OA" if has_fulltext and oa.get("is_oa")
            else "Full-Text Indexed" if has_fulltext
            else "Abstract Only" if abstract
            else "Metadata Only"
        ),
        "publication_year": raw.get("publication_year"),
        "publication_date": raw.get("publication_date"),
        "type": raw.get("type"),
        "cited_by_count": raw.get("cited_by_count") or 0,
        "referenced_works_count": raw.get("referenced_works_count") or len(raw.get("referenced_works") or []),
        "is_retracted": bool(raw.get("is_retracted")),
        "is_oa": bool(oa.get("is_oa")),
        "oa_status": oa.get("oa_status") or "closed",
        "oa_url": oa.get("oa_url") or primary_loc.get("pdf_url") or primary_loc.get("landing_page_url"),
        "landing_page_url": primary_loc.get("landing_page_url"),
        "source": {
            "id": _short_id(source.get("id")),
            "display_name": source.get("display_name"),
            "issn_l": source.get("issn_l"),
            "type": source.get("type"),
        } if source else None,
        "primary_topic": {
            "id": _short_id(primary_topic.get("id")),
            "display_name": primary_topic.get("display_name"),
            "field": (primary_topic.get("field") or {}).get("display_name"),
            "domain": (primary_topic.get("domain") or {}).get("display_name"),
        } if primary_topic else None,
        "keywords": [k.get("display_name") for k in (raw.get("keywords") or []) if k.get("display_name")][:10],
        "authors": authors,
        "biblio": raw.get("biblio") or {},
        "counts_by_year": raw.get("counts_by_year") or [],
        "referenced_works": [_short_id(r) for r in (raw.get("referenced_works") or [])[:50]],
        "related_works": [_short_id(r) for r in (raw.get("related_works") or [])[:20]],
        "grants": raw.get("grants") or [],
        "provenance": {
            "provider": "openalex",
            "provider_id": _short_id(raw.get("id")),
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "alternate_ids": {},
        },
    }


def _build_work_filter_string(filters: dict[str, Any], query: str = "", search_scope: str = "all") -> tuple[str | None, str | None]:
    """Build OpenAlex filter string and optional top-level search parameter."""
    parts: list[str] = []
    top_search: str | None = None

    q = (query or "").strip()
    if q:
        if search_scope == "title":
            parts.append(f"title.search:{q}")
        elif search_scope == "abstract":
            parts.append(f"abstract.search:{q}")
        elif search_scope == "title_and_abstract":
            parts.append(f"title_and_abstract.search:{q}")
        elif search_scope == "fulltext_indexed":
            parts.append(f"fulltext.search:{q}")
            parts.append("has_fulltext:true")
        elif search_scope == "doi":
            doi = normalize_doi(q) or q
            parts.append(f"doi:{doi}")
        else:
            top_search = q

    year_from = filters.get("year_from")
    year_to = filters.get("year_to")
    if year_from and year_to:
        parts.append(f"publication_year:{int(year_from)}-{int(year_to)}")
    elif year_from:
        parts.append(f"publication_year:>{int(year_from) - 1}")
    elif year_to:
        parts.append(f"publication_year:<{int(year_to) + 1}")

    if filters.get("is_oa") is not None:
        parts.append(f"is_oa:{'true' if filters['is_oa'] else 'false'}")
    if filters.get("has_fulltext") is not None:
        parts.append(f"has_fulltext:{'true' if filters['has_fulltext'] else 'false'}")
    if filters.get("oa_status"):
        parts.append(f"open_access.oa_status:{filters['oa_status']}")
    if filters.get("work_type"):
        parts.append(f"type:{filters['work_type']}")
    if filters.get("min_citations") is not None:
        parts.append(f"cited_by_count:>{int(filters['min_citations']) - 1}")
    if filters.get("author_id"):
        parts.append(f"authorships.author.id:{filters['author_id']}")
    if filters.get("source_id"):
        parts.append(f"primary_location.source.id:{filters['source_id']}")
    if filters.get("institution_id"):
        parts.append(f"authorships.institutions.id:{filters['institution_id']}")
    if filters.get("topic_id"):
        parts.append(f"primary_topic.id:{filters['topic_id']}")
    if filters.get("funder_id"):
        parts.append(f"grants.funder:{filters['funder_id']}")
    if filters.get("publisher_id"):
        parts.append(f"primary_location.source.publisher_lineage:{filters['publisher_id']}")
    if filters.get("country_code"):
        parts.append(f"authorships.institutions.country_code:{filters['country_code'].lower()}")
    if filters.get("language"):
        parts.append(f"language:{filters['language'].lower()}")
    if filters.get("cites"):
        parts.append(f"cites:{filters['cites']}")

    return (",".join(parts) if parts else None), top_search


async def search_works(
    db: Session | None,
    query: str = "",
    search_scope: str = "all",
    filters: dict[str, Any] | None = None,
    sort: str = "relevance_score:desc",
    page: int = 1,
    per_page: int = 20,
) -> dict[str, Any]:
    """Query OpenAlex /works with caching, filtering, and normalized provenance."""
    filters = filters or {}
    filter_str, top_search = _build_work_filter_string(filters, query=query, search_scope=search_scope)

    params = _base_params()
    params["page"] = max(1, page)
    params["per-page"] = min(max(1, per_page), 100)
    params["select"] = WORK_SELECT_FIELDS
    if top_search:
        params["search"] = top_search
    if filter_str:
        params["filter"] = filter_str
    if sort and (top_search or not sort.startswith("relevance_score")):
        params["sort"] = sort
    elif not top_search and sort.startswith("relevance_score"):
        params["sort"] = "cited_by_count:desc"

    url = f"{OPENALEX_BASE}/works"
    ck = make_cache_key("openalex", url, params)
    cached = get_cached_response(db, ck)
    if cached:
        return {**cached, "cached": True}

    data = await fetch_json_with_retry(url, params=params)
    meta = data.get("meta") or {}
    results = [normalize_openalex_work(w, search_scope=search_scope) for w in (data.get("results") or [])]

    out = {
        "provider": "openalex",
        "total": meta.get("count", len(results)),
        "page": meta.get("page", page),
        "per_page": meta.get("per_page", per_page),
        "db_response_time_ms": meta.get("db_response_time_ms"),
        "search_scope": search_scope,
        "oql": (meta.get("x_query") or {}).get("oql"),
        "results": results,
        "cached": False,
    }
    set_cached_response(db, ck, "openalex", out)
    return out


async def get_work(db: Session | None, work_id: str) -> dict[str, Any]:
    """Fetch a single OpenAlex work by ID (W...) or DOI."""
    clean_id = work_id.strip()
    if clean_id.lower().startswith("10."):
        clean_id = f"https://doi.org/{clean_id}"
    url = f"{OPENALEX_BASE}/works/{clean_id}"
    params = _base_params()
    ck = make_cache_key("openalex", url, params)
    cached = get_cached_response(db, ck)
    if cached:
        return {**cached, "cached": True}

    raw = await fetch_json_with_retry(url, params=params)
    normalized = normalize_openalex_work(raw, search_scope="detail")
    set_cached_response(db, ck, "openalex", normalized)
    return {**normalized, "cached": False}


async def search_entities(
    db: Session | None,
    entity_type: str,
    query: str = "",
    country_code: str | None = None,
    sort: str = "cited_by_count:desc",
    page: int = 1,
    per_page: int = 20,
) -> dict[str, Any]:
    """Search OpenAlex authors, sources, institutions, topics, publishers, or funders."""
    allowed = {"authors", "sources", "institutions", "topics", "publishers", "funders"}
    if entity_type not in allowed:
        raise ValueError(f"Unsupported entity type: {entity_type}")

    params = _base_params()
    params["page"] = max(1, page)
    params["per-page"] = min(max(1, per_page), 50)
    if query.strip():
        params["search"] = query.strip()
    if country_code:
        params["filter"] = f"country_code:{country_code.lower()}"
    if sort and (query.strip() or not sort.startswith("relevance_score")):
        params["sort"] = sort
    elif not query.strip() and sort.startswith("relevance_score"):
        params["sort"] = "cited_by_count:desc"

    url = f"{OPENALEX_BASE}/{entity_type}"
    ck = make_cache_key("openalex", url, params)
    cached = get_cached_response(db, ck)
    if cached:
        return {**cached, "cached": True}

    data = await fetch_json_with_retry(url, params=params)
    meta = data.get("meta") or {}
    results = []
    for item in data.get("results") or []:
        results.append({
            "id": _short_id(item.get("id")),
            "openalex_url": item.get("id"),
            "entity_type": entity_type,
            "display_name": item.get("display_name"),
            "works_count": item.get("works_count") or 0,
            "cited_by_count": item.get("cited_by_count") or 0,
            "country_code": item.get("country_code"),
            "country_codes": item.get("country_codes") or [],
            "orcid": item.get("orcid"),
            "ror": item.get("ror"),
            "issn_l": item.get("issn_l"),
            "type": item.get("type"),
            "is_oa": item.get("is_oa"),
            "homepage_url": item.get("homepage_url"),
            "description": item.get("description"),
            "summary_stats": item.get("summary_stats") or {},
            "counts_by_year": item.get("counts_by_year") or [],
            "last_known_institutions": [
                {"id": _short_id(i.get("id")), "display_name": i.get("display_name"), "country_code": i.get("country_code")}
                for i in (item.get("last_known_institutions") or [])
            ],
            "domain": (item.get("domain") or {}).get("display_name"),
            "field": (item.get("field") or {}).get("display_name"),
            "subfield": (item.get("subfield") or {}).get("display_name"),
            "keywords": item.get("keywords") or [],
            "host_organization_name": item.get("host_organization_name"),
        })

    out = {
        "provider": "openalex",
        "entity_type": entity_type,
        "total": meta.get("count", len(results)),
        "page": meta.get("page", page),
        "per_page": meta.get("per_page", per_page),
        "results": results,
        "cached": False,
    }
    set_cached_response(db, ck, "openalex", out)
    return out


async def get_entity(db: Session | None, entity_type: str, entity_id: str) -> dict[str, Any]:
    """Fetch a single entity dossier by OpenAlex ID."""
    allowed = {"authors", "sources", "institutions", "topics", "publishers", "funders"}
    if entity_type not in allowed:
        raise ValueError(f"Unsupported entity type: {entity_type}")
    url = f"{OPENALEX_BASE}/{entity_type}/{entity_id.strip()}"
    params = _base_params()
    ck = make_cache_key("openalex", url, params)
    cached = get_cached_response(db, ck)
    if cached:
        return {**cached, "cached": True}

    raw = await fetch_json_with_retry(url, params=params)
    out = {
        "id": _short_id(raw.get("id")),
        "openalex_url": raw.get("id"),
        "entity_type": entity_type,
        "display_name": raw.get("display_name"),
        "works_count": raw.get("works_count") or 0,
        "cited_by_count": raw.get("cited_by_count") or 0,
        "summary_stats": raw.get("summary_stats") or {},
        "counts_by_year": raw.get("counts_by_year") or [],
        "country_code": raw.get("country_code"),
        "country_codes": raw.get("country_codes") or [],
        "homepage_url": raw.get("homepage_url"),
        "orcid": raw.get("orcid"),
        "ror": raw.get("ror"),
        "issn_l": raw.get("issn_l"),
        "issn": raw.get("issn") or [],
        "type": raw.get("type"),
        "is_oa": raw.get("is_oa"),
        "apc_usd": raw.get("apc_usd"),
        "description": raw.get("description"),
        "last_known_institutions": raw.get("last_known_institutions") or [],
        "topics": raw.get("topics") or [],
        "domain": raw.get("domain"),
        "field": raw.get("field"),
        "subfield": raw.get("subfield"),
        "keywords": raw.get("keywords") or [],
        "host_organization_name": raw.get("host_organization_name"),
        "awards_count": raw.get("awards_count"),
        "provenance": {
            "provider": "openalex",
            "provider_id": _short_id(raw.get("id")),
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
        },
        "cached": False,
    }
    set_cached_response(db, ck, "openalex", out)
    return out


async def group_works_by(
    db: Session | None,
    group_field: str,
    query: str = "",
    filters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run an OpenAlex group_by aggregation for bibliometric analytics."""
    filters = filters or {}
    filter_str, top_search = _build_work_filter_string(filters, query=query, search_scope="all")
    params = _base_params()
    params["group_by"] = group_field
    params["per-page"] = 1
    if top_search:
        params["search"] = top_search
    if filter_str:
        params["filter"] = filter_str

    url = f"{OPENALEX_BASE}/works"
    ck = make_cache_key("openalex", f"{url}#group_by:{group_field}", params)
    cached = get_cached_response(db, ck)
    if cached:
        return {**cached, "cached": True}

    data = await fetch_json_with_retry(url, params=params)
    out = {
        "group_field": group_field,
        "total": (data.get("meta") or {}).get("count", 0),
        "groups": data.get("group_by") or [],
        "cached": False,
    }
    set_cached_response(db, ck, "openalex", out)
    return out


async def autocomplete(db: Session | None, query: str) -> dict[str, Any]:
    """Query OpenAlex /autocomplete for instant entity & work suggestions."""
    q = query.strip()
    if len(q) < 2:
        return {"results": []}
    url = f"{OPENALEX_BASE}/autocomplete"
    params = _base_params()
    params["q"] = q
    ck = make_cache_key("openalex", url, params)
    cached = get_cached_response(db, ck)
    if cached:
        return {**cached, "cached": True}

    data = await fetch_json_with_retry(url, params=params)
    results = [
        {
            "id": _short_id(item.get("id")),
            "display_name": item.get("display_name"),
            "entity_type": item.get("entity_type"),
            "hint": item.get("hint"),
            "cited_by_count": item.get("cited_by_count") or 0,
            "works_count": item.get("works_count") or 0,
        }
        for item in (data.get("results") or [])[:10]
    ]
    out = {"results": results, "cached": False}
    set_cached_response(db, ck, "openalex", out, ttl_seconds=1800)
    return out

