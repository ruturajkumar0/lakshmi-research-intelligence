"""Secondary scholarly provider adapters: Crossref, Europe PMC, PubMed, ORCID, DataCite, ROR, Unpaywall."""
import asyncio
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from ..config import get_settings
from .base import (
    deduplicate_works,
    fetch_json_with_retry,
    get_cached_response,
    make_cache_key,
    normalize_doi,
    set_cached_response,
)
from . import openalex

settings = get_settings()


async def search_crossref(db: Session | None, query: str, rows: int = 10) -> list[dict[str, Any]]:
    url = "https://api.crossref.org/works"
    params = {"query": query, "rows": min(rows, 50), "mailto": settings.crossref_mailto}
    ck = make_cache_key("crossref", url, params)
    cached = get_cached_response(db, ck)
    if cached:
        return cached.get("results", [])

    data = await fetch_json_with_retry(url, params=params)
    items = (data.get("message") or {}).get("items") or []
    results = []
    now = datetime.now(timezone.utc).isoformat()
    for item in items:
        doi = normalize_doi(item.get("DOI"))
        title_list = item.get("title") or []
        title = title_list[0] if title_list else "Untitled"
        issued = ((item.get("issued") or {}).get("date-parts") or [[None]])[0]
        year = issued[0] if issued else None
        authors = [
            {
                "id": a.get("ORCID"),
                "display_name": " ".join(p for p in [a.get("given"), a.get("family")] if p) or "Unknown",
                "orcid": a.get("ORCID"),
                "institutions": [{"display_name": aff.get("name")} for aff in (a.get("affiliation") or []) if aff.get("name")],
            }
            for a in (item.get("author") or [])[:15]
        ]
        container = (item.get("container-title") or [None])[0]
        results.append({
            "id": f"cr:{doi or title[:32]}",
            "doi": doi,
            "doi_url": f"https://doi.org/{doi}" if doi else None,
            "title": title,
            "abstract": (item.get("abstract") or "").replace("<jats:p>", "").replace("</jats:p>", "").strip(),
            "has_abstract": bool(item.get("abstract")),
            "has_fulltext": False,
            "search_scope": "metadata",
            "text_availability_label": "Abstract Only" if item.get("abstract") else "Metadata Only",
            "publication_year": year,
            "type": item.get("type"),
            "cited_by_count": item.get("is-referenced-by-count") or 0,
            "is_oa": False,
            "oa_status": "unknown",
            "oa_url": item.get("URL"),
            "source": {"display_name": container} if container else None,
            "authors": authors,
            "keywords": item.get("subject") or [],
            "provenance": {"provider": "crossref", "provider_id": doi or item.get("URL"), "retrieved_at": now, "alternate_ids": {}},
        })
    set_cached_response(db, ck, "crossref", {"results": results})
    return results


async def search_europe_pmc(db: Session | None, query: str, page_size: int = 10) -> list[dict[str, Any]]:
    url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
    params = {"query": query, "format": "json", "pageSize": min(page_size, 50), "resultType": "core"}
    ck = make_cache_key("europepmc", url, params)
    cached = get_cached_response(db, ck)
    if cached:
        return cached.get("results", [])

    data = await fetch_json_with_retry(url, params=params)
    items = (data.get("resultList") or {}).get("result") or []
    results = []
    now = datetime.now(timezone.utc).isoformat()
    for item in items:
        doi = normalize_doi(item.get("doi"))
        is_oa = str(item.get("isOpenAccess", "")).upper() == "Y"
        pmcid = item.get("pmcid")
        abstract = item.get("abstractText") or ""
        results.append({
            "id": f"epmc:{item.get('id')}",
            "doi": doi,
            "doi_url": f"https://doi.org/{doi}" if doi else None,
            "title": item.get("title") or "Untitled",
            "abstract": abstract,
            "has_abstract": bool(abstract),
            "has_fulltext": bool(pmcid and is_oa),
            "search_scope": "abstract",
            "text_availability_label": "Full-Text OA (Europe PMC)" if (pmcid and is_oa) else ("Abstract Only" if abstract else "Metadata Only"),
            "publication_year": int(item["pubYear"]) if str(item.get("pubYear", "")).isdigit() else None,
            "type": item.get("pubType"),
            "cited_by_count": item.get("citedByCount") or 0,
            "is_oa": is_oa,
            "oa_status": "gold" if is_oa else "closed",
            "oa_url": f"https://europepmc.org/article/PMC/{pmcid}" if (pmcid and is_oa) else None,
            "source": {"display_name": item.get("journalTitle")} if item.get("journalTitle") else None,
            "authors": [
                {"display_name": a.get("fullName") or "Unknown", "institutions": []}
                for a in ((item.get("authorList") or {}).get("author") or [])[:15]
            ],
            "keywords": [],
            "provenance": {"provider": "europepmc", "provider_id": item.get("id"), "retrieved_at": now, "alternate_ids": {"pmid": item.get("pmid"), "pmcid": pmcid}},
        })
    set_cached_response(db, ck, "europepmc", {"results": results})
    return results


async def search_pubmed(db: Session | None, query: str, retmax: int = 10) -> list[dict[str, Any]]:
    esearch_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
    params: dict[str, Any] = {"db": "pubmed", "term": query, "retmode": "json", "retmax": min(retmax, 30)}
    if settings.ncbi_api_key:
        params["api_key"] = settings.ncbi_api_key
    ck = make_cache_key("pubmed", esearch_url, params)
    cached = get_cached_response(db, ck)
    if cached:
        return cached.get("results", [])

    search_data = await fetch_json_with_retry(esearch_url, params=params)
    pmids = (search_data.get("esearchresult") or {}).get("idlist") or []
    if not pmids:
        return []

    esummary_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
    sum_params: dict[str, Any] = {"db": "pubmed", "id": ",".join(pmids), "retmode": "json"}
    if settings.ncbi_api_key:
        sum_params["api_key"] = settings.ncbi_api_key
    sum_data = await fetch_json_with_retry(esummary_url, params=sum_params)
    res_map = sum_data.get("result") or {}
    now = datetime.now(timezone.utc).isoformat()
    results = []
    for pmid in pmids:
        item = res_map.get(pmid)
        if not isinstance(item, dict):
            continue
        doi = None
        for aid in item.get("articleids") or []:
            if aid.get("idtype") == "doi":
                doi = normalize_doi(aid.get("value"))
        pubdate = item.get("pubdate") or ""
        year = int(pubdate[:4]) if len(pubdate) >= 4 and pubdate[:4].isdigit() else None
        results.append({
            "id": f"pmid:{pmid}",
            "doi": doi,
            "doi_url": f"https://doi.org/{doi}" if doi else None,
            "title": item.get("title") or "Untitled",
            "abstract": "",
            "has_abstract": False,
            "has_fulltext": False,
            "search_scope": "metadata",
            "text_availability_label": "PubMed Metadata",
            "publication_year": year,
            "type": (item.get("pubtype") or ["article"])[0],
            "cited_by_count": 0,
            "is_oa": False,
            "oa_status": "unknown",
            "oa_url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            "source": {"display_name": item.get("fulljournalname") or item.get("source")},
            "authors": [{"display_name": a.get("name"), "institutions": []} for a in (item.get("authors") or [])[:15]],
            "keywords": [],
            "provenance": {"provider": "pubmed", "provider_id": pmid, "retrieved_at": now, "alternate_ids": {}},
        })
    set_cached_response(db, ck, "pubmed", {"results": results})
    return results


async def search_datacite(db: Session | None, query: str, page_size: int = 10) -> list[dict[str, Any]]:
    url = "https://api.datacite.org/dois"
    params = {"query": query, "page[size]": min(page_size, 25)}
    ck = make_cache_key("datacite", url, params)
    cached = get_cached_response(db, ck)
    if cached:
        return cached.get("results", [])

    data = await fetch_json_with_retry(url, params=params)
    now = datetime.now(timezone.utc).isoformat()
    results = []
    for item in data.get("data") or []:
        attrs = item.get("attributes") or {}
        doi = normalize_doi(attrs.get("doi"))
        titles = attrs.get("titles") or []
        title = titles[0].get("title") if titles else "Untitled Dataset/Work"
        descs = attrs.get("descriptions") or []
        abstract = descs[0].get("description") if descs else ""
        results.append({
            "id": f"dc:{doi or item.get('id')}",
            "doi": doi,
            "doi_url": f"https://doi.org/{doi}" if doi else None,
            "title": title,
            "abstract": abstract,
            "has_abstract": bool(abstract),
            "has_fulltext": False,
            "search_scope": "metadata",
            "text_availability_label": "DataCite Record",
            "publication_year": attrs.get("publicationYear"),
            "type": (attrs.get("types") or {}).get("resourceTypeGeneral") or "dataset",
            "cited_by_count": attrs.get("citationCount") or 0,
            "is_oa": True,
            "oa_status": "open",
            "oa_url": attrs.get("url"),
            "source": {"display_name": attrs.get("publisher")} if attrs.get("publisher") else None,
            "authors": [{"display_name": c.get("name"), "institutions": []} for c in (attrs.get("creators") or [])[:15] if c.get("name")],
            "keywords": [s.get("subject") for s in (attrs.get("subjects") or [])[:8] if s.get("subject")],
            "provenance": {"provider": "datacite", "provider_id": doi or item.get("id"), "retrieved_at": now, "alternate_ids": {}},
        })
    set_cached_response(db, ck, "datacite", {"results": results})
    return results


async def lookup_unpaywall(db: Session | None, doi: str) -> dict[str, Any]:
    clean = normalize_doi(doi)
    if not clean:
        raise ValueError("Invalid DOI")
    url = f"https://api.unpaywall.org/v2/{clean}"
    params = {"email": settings.unpaywall_email}
    ck = make_cache_key("unpaywall", url, params)
    cached = get_cached_response(db, ck)
    if cached:
        return cached
    data = await fetch_json_with_retry(url, params=params)
    set_cached_response(db, ck, "unpaywall", data)
    return data


async def lookup_orcid(db: Session | None, orcid_id: str) -> dict[str, Any]:
    clean = orcid_id.strip().replace("https://orcid.org/", "")
    url = f"https://pub.orcid.org/v3.0/{clean}/record"
    ck = make_cache_key("orcid", url, {})
    cached = get_cached_response(db, ck)
    if cached:
        return cached
    data = await fetch_json_with_retry(url, headers={"Accept": "application/json"})
    set_cached_response(db, ck, "orcid", data)
    return data


async def search_ror(db: Session | None, query: str) -> dict[str, Any]:
    url = "https://api.ror.org/v2/organizations"
    params = {"query": query}
    ck = make_cache_key("ror", url, params)
    cached = get_cached_response(db, ck)
    if cached:
        return cached
    data = await fetch_json_with_retry(url, params=params)
    set_cached_response(db, ck, "ror", data)
    return data


async def federated_search(
    db: Session | None,
    query: str,
    providers: list[str],
    per_provider: int = 10,
) -> dict[str, Any]:
    """Query multiple scholarly providers concurrently, normalize, and deduplicate."""
    tasks = []
    chosen = []
    if "openalex" in providers:
        chosen.append("openalex")
        tasks.append(openalex.search_works(db, query=query, per_page=per_provider))
    if "europepmc" in providers:
        chosen.append("europepmc")
        tasks.append(search_europe_pmc(db, query=query, page_size=per_provider))
    if "crossref" in providers:
        chosen.append("crossref")
        tasks.append(search_crossref(db, query=query, rows=per_provider))
    if "pubmed" in providers:
        chosen.append("pubmed")
        tasks.append(search_pubmed(db, query=query, retmax=per_provider))
    if "datacite" in providers:
        chosen.append("datacite")
        tasks.append(search_datacite(db, query=query, page_size=per_provider))

    raw_outputs = await asyncio.gather(*tasks, return_exceptions=True)
    combined: list[dict[str, Any]] = []
    provider_status: dict[str, dict[str, Any]] = {}

    for prov, res in zip(chosen, raw_outputs):
        if isinstance(res, Exception):
            provider_status[prov] = {"status": "error", "error": str(res), "count": 0}
            continue
        items = res.get("results", []) if isinstance(res, dict) else res
        provider_status[prov] = {"status": "ok", "count": len(items)}
        combined.extend(items)

    deduped = deduplicate_works(combined)
    return {
        "query": query,
        "providers_queried": chosen,
        "provider_status": provider_status,
        "raw_count": len(combined),
        "deduplicated_count": len(deduped),
        "duplicates_removed": len(combined) - len(deduped),
        "results": deduped,
    }
