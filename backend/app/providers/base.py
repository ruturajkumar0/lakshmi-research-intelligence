"""Shared provider utilities: persistent caching, HTTP retries, normalization, and deduplication."""
import asyncio
import hashlib
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import ProviderCache

logger = logging.getLogger("lri.providers")
settings = get_settings()


def reconstruct_abstract(inverted_index: dict[str, list[int]] | None) -> str:
    """Deterministically reconstruct plain-text abstract from OpenAlex inverted index."""
    if not inverted_index or not isinstance(inverted_index, dict):
        return ""
    max_pos = -1
    for positions in inverted_index.values():
        if positions:
            local_max = max(positions)
            if local_max > max_pos:
                max_pos = local_max
    if max_pos < 0 or max_pos > 20000:
        return ""
    words = [""] * (max_pos + 1)
    for word, positions in inverted_index.items():
        for pos in positions:
            if 0 <= pos <= max_pos:
                words[pos] = word
    return " ".join(w for w in words if w).strip()


def normalize_doi(doi: str | None) -> str | None:
    """Normalize a DOI string to lowercase bare identifier (10.xxxx/...)."""
    if not doi:
        return None
    cleaned = doi.strip()
    cleaned = re.sub(r"^https?://(dx\.)?doi\.org/", "", cleaned, flags=re.IGNORECASE)
    cleaned = cleaned.strip().lower()
    return cleaned if cleaned.startswith("10.") else None


def normalize_title_key(title: str | None) -> str:
    """Normalize title for fuzzy duplicate detection."""
    if not title:
        return ""
    return re.sub(r"[^a-z0-9]+", "", title.lower())


def make_cache_key(provider: str, url: str, params: dict[str, Any] | None = None) -> str:
    raw = json.dumps({"provider": provider, "url": url, "params": params or {}}, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def get_cached_response(db: Session | None, cache_key: str) -> dict[str, Any] | None:
    if db is None:
        return None
    now = datetime.now(timezone.utc)
    row = db.query(ProviderCache).filter(ProviderCache.cache_key == cache_key).first()
    if not row:
        return None
    expires_at = row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < now:
        return None
    return row.payload_json


def set_cached_response(
    db: Session | None,
    cache_key: str,
    provider: str,
    payload: dict[str, Any],
    ttl_seconds: int | None = None,
) -> None:
    if db is None:
        return
    ttl = ttl_seconds or settings.cache_ttl_seconds
    now = datetime.now(timezone.utc)
    expires = now + timedelta(seconds=ttl)
    row = db.query(ProviderCache).filter(ProviderCache.cache_key == cache_key).first()
    if row:
        row.payload_json = payload
        row.retrieved_at = now
        row.expires_at = expires
    else:
        db.add(
            ProviderCache(
                cache_key=cache_key,
                provider=provider,
                payload_json=payload,
                retrieved_at=now,
                expires_at=expires,
            )
        )
    try:
        db.commit()
    except Exception:
        db.rollback()


async def fetch_json_with_retry(
    url: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 15.0,
    max_retries: int = 3,
) -> dict[str, Any]:
    """Fetch JSON from an external API with exponential backoff and polite User-Agent."""
    req_headers = {
        "User-Agent": f"LakshmiResearchIntelligence/1.0 (mailto:{settings.openalex_email})",
        "Accept": "application/json",
    }
    if headers:
        req_headers.update(headers)

    last_exc: Exception | None = None
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        for attempt in range(max_retries):
            try:
                resp = await client.get(url, params=params, headers=req_headers)
                if resp.status_code in (429, 500, 502, 503, 504):
                    wait_s = min(2 ** attempt * 0.6, 4.0)
                    logger.warning("Transient HTTP %s from %s; retrying in %.1fs", resp.status_code, url, wait_s)
                    await asyncio.sleep(wait_s)
                    continue
                resp.raise_for_status()
                return resp.json()
            except (httpx.HTTPError, ValueError) as exc:
                last_exc = exc
                if attempt < max_retries - 1:
                    await asyncio.sleep(0.5 * (attempt + 1))
                else:
                    raise
    if last_exc:
        raise last_exc
    raise RuntimeError(f"Failed to fetch {url}")


def deduplicate_works(works: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate normalized work records by normalized DOI, then normalized title+year."""
    seen_dois: dict[str, int] = {}
    seen_titles: dict[str, int] = {}
    deduped: list[dict[str, Any]] = []

    for work in works:
        doi = normalize_doi(work.get("doi"))
        title_key = normalize_title_key(work.get("title"))
        year = work.get("publication_year")
        title_year_key = f"{title_key}:{year}" if title_key else ""

        if doi and doi in seen_dois:
            existing = deduped[seen_dois[doi]]
            _merge_provenance(existing, work)
            continue
        if title_year_key and title_year_key in seen_titles:
            existing = deduped[seen_titles[title_year_key]]
            _merge_provenance(existing, work)
            continue

        idx = len(deduped)
        if doi:
            seen_dois[doi] = idx
        if title_year_key:
            seen_titles[title_year_key] = idx
        deduped.append(work)

    return deduped


def _merge_provenance(target: dict[str, Any], incoming: dict[str, Any]) -> None:
    """Merge alternate provider IDs and fill missing abstract/OA URL without overwriting primary."""
    prov = target.setdefault("provenance", {})
    alt_ids = prov.setdefault("alternate_ids", {})
    inc_prov = incoming.get("provenance", {})
    if inc_prov.get("provider"):
        alt_ids[inc_prov["provider"]] = inc_prov.get("provider_id")
    if not target.get("abstract") and incoming.get("abstract"):
        target["abstract"] = incoming["abstract"]
        target["abstract_source"] = inc_prov.get("provider")
    if not target.get("oa_url") and incoming.get("oa_url"):
        target["oa_url"] = incoming["oa_url"]
        target["is_oa"] = True
