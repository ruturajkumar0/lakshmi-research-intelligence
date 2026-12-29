"""Hybrid scholarly search engine: SQLite FTS5 BM25 + TF-IDF/SVD semantic similarity + explainable fusion."""
import json
import math
import re
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy.orm import Session

from ..config import get_settings
from ..providers import openalex
from ..providers.base import deduplicate_works, normalize_doi
from .query_intel import (
    expand_biomedical_synonyms,
    extract_highlighted_snippet,
    generate_related_queries,
    parse_scholarly_query,
    suggest_spelling,
)

settings = get_settings()

_SEARCH_METRICS = {
    "total_queries": 0,
    "zero_result_queries": 0,
    "avg_latency_ms": 0.0,
    "indexed_works_count": 0,
}


def _fts_db_path() -> str:
    if settings.database_url.startswith("sqlite:///"):
        p = Path(settings.database_url.replace("sqlite:///", "", 1))
        p.parent.mkdir(parents=True, exist_ok=True)
        return str(p)
    return str(Path(__file__).resolve().parent.parent.parent / "data" / "lri_fts.db")


def _get_fts_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(_fts_db_path(), check_same_thread=False)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS indexed_works (
            work_id TEXT PRIMARY KEY,
            doi TEXT,
            title TEXT,
            publication_year INTEGER,
            cited_by_count INTEGER,
            payload_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS works_fts USING fts5(
            work_id UNINDEXED,
            doi,
            title,
            abstract,
            authors,
            source,
            keywords
        )
        """
    )
    return conn


def index_works_incremental(works: list[dict[str, Any]]) -> int:
    """Incrementally upsert normalized works into local SQLite FTS5 lexical index."""
    if not works:
        return 0
    conn = _get_fts_conn()
    now = datetime.now(timezone.utc).isoformat()
    count = 0
    try:
        for w in works:
            wid = w.get("id")
            if not wid:
                continue
            doi = w.get("doi") or ""
            title = w.get("title") or ""
            abstract = w.get("abstract") or ""
            authors = ", ".join(a.get("display_name", "") for a in (w.get("authors") or []))
            source = (w.get("source") or {}).get("display_name") or ""
            keywords = ", ".join(w.get("keywords") or [])

            conn.execute(
                """
                INSERT INTO indexed_works (work_id, doi, title, publication_year, cited_by_count, payload_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(work_id) DO UPDATE SET
                    doi=excluded.doi,
                    title=excluded.title,
                    publication_year=excluded.publication_year,
                    cited_by_count=excluded.cited_by_count,
                    payload_json=excluded.payload_json,
                    updated_at=excluded.updated_at
                """,
                (wid, doi, title, w.get("publication_year"), w.get("cited_by_count") or 0, json.dumps(w), now),
            )
            conn.execute("DELETE FROM works_fts WHERE work_id = ?", (wid,))
            conn.execute(
                "INSERT INTO works_fts (work_id, doi, title, abstract, authors, source, keywords) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (wid, doi, title, abstract, authors, source, keywords),
            )
            count += 1
        conn.commit()
        row = conn.execute("SELECT COUNT(*) FROM indexed_works").fetchone()
        _SEARCH_METRICS["indexed_works_count"] = int(row[0]) if row else 0
    finally:
        conn.close()
    return count


def search_local_fts(query: str, limit: int = 20) -> list[tuple[dict[str, Any], float]]:
    """Query local SQLite FTS5 using weighted BM25."""
    tokens = re.findall(r"[A-Za-z0-9\-]{2,}", query or "")
    if not tokens:
        return []
    fts_expr = " OR ".join(f'"{t}"' for t in tokens[:8])
    conn = _get_fts_conn()
    try:
        rows = conn.execute(
            """
            SELECT iw.payload_json, bm25(works_fts, 4.0, 3.0, 1.5, 1.5, 1.0, 2.0) AS score
            FROM works_fts
            JOIN indexed_works iw ON iw.work_id = works_fts.work_id
            WHERE works_fts MATCH ?
            ORDER BY score ASC
            LIMIT ?
            """,
            (fts_expr, limit),
        ).fetchall()
        results: list[tuple[dict[str, Any], float]] = []
        for payload_str, raw_bm25 in rows:
            # SQLite bm25() returns negative values where more negative = better match
            norm_bm25 = min(1.0, max(0.0, (-float(raw_bm25)) / 12.0))
            results.append((json.loads(payload_str), norm_bm25))
        return results
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()


def _compute_semantic_scores(query_text: str, works: list[dict[str, Any]]) -> list[float]:
    """Compute TF-IDF + TruncatedSVD semantic cosine similarity between query and candidate works."""
    if not works or not query_text.strip():
        return [0.0] * len(works)

    docs = [
        " ".join([
            w.get("title") or "",
            w.get("abstract") or "",
            " ".join(w.get("keywords") or []),
            (w.get("primary_topic") or {}).get("display_name") or "",
        ])
        for w in works
    ]
    corpus = [query_text] + docs
    try:
        vec = TfidfVectorizer(stop_words="english", max_features=4096, ngram_range=(1, 2))
        tfidf = vec.fit_transform(corpus)
        if tfidf.shape[0] >= 4 and tfidf.shape[1] >= 12:
            n_comp = min(24, tfidf.shape[0] - 1, tfidf.shape[1] - 1)
            svd = TruncatedSVD(n_components=n_comp, random_state=42)
            dense = svd.fit_transform(tfidf)
            sims = cosine_similarity(dense[0:1], dense[1:]).flatten()
        else:
            sims = cosine_similarity(tfidf[0:1], tfidf[1:]).flatten()
        return [float(max(0.0, min(1.0, s))) for s in sims]
    except Exception:
        return [0.0] * len(works)


def rerank_hybrid(
    works: list[dict[str, Any]],
    raw_query: str,
    expanded_terms: list[str],
    fts_scores: dict[str, float] | None = None,
) -> list[dict[str, Any]]:
    """Apply explainable hybrid lexical + semantic + freshness + contextual citation ranking."""
    if not works:
        return []
    fts_scores = fts_scores or {}
    parsed = parse_scholarly_query(raw_query)
    clean_q = parsed["clean_terms"] or raw_query
    semantic_query = " ".join([clean_q] + expanded_terms).strip()
    sem_scores = _compute_semantic_scores(semantic_query, works)

    q_tokens = [t.lower() for t in re.findall(r"[A-Za-z0-9\-]{2,}", clean_q)]
    syn_tokens = [s.lower() for s in expanded_terms]
    all_highlight_terms = list(dict.fromkeys(q_tokens + syn_tokens))
    norm_doi_q = normalize_doi(parsed["field_filters"].get("doi") or raw_query)
    current_year = 2026

    scored_works: list[dict[str, Any]] = []
    for idx, w in enumerate(works):
        title_low = (w.get("title") or "").lower()
        abs_low = (w.get("abstract") or "").lower()

        # Lexical score: combine FTS5 BM25 (if available) + exact token coverage in title/abstract
        token_hits = sum(1 for t in q_tokens if t in title_low or t in abs_low)
        token_cov = (token_hits / len(q_tokens)) if q_tokens else 0.5
        bm25_s = fts_scores.get(w["id"], token_cov * 0.85)
        lexical_score = round(min(1.0, 0.55 * bm25_s + 0.45 * token_cov), 4)

        semantic_score = round(sem_scores[idx], 4)

        # Exact DOI or exact phrase boost
        exact_boost = 0.0
        if norm_doi_q and w.get("doi") == norm_doi_q:
            exact_boost += 0.45
        if clean_q and clean_q.lower() in title_low:
            exact_boost += 0.25
        for phrase in parsed["exact_phrases"]:
            if phrase.lower() in title_low or phrase.lower() in abs_low:
                exact_boost += 0.20

        # Freshness score (0..1)
        yr = w.get("publication_year")
        if yr and isinstance(yr, int):
            age = max(0, current_year - yr)
            freshness_score = round(math.exp(-age / 12.0), 4)
        else:
            freshness_score = 0.2

        # Contextual citation score (log-scaled, capped so it never overrides relevance)
        cites = w.get("cited_by_count") or 0
        citation_context = round(min(1.0, math.log1p(cites) / 11.0), 4)

        hybrid_score = round(
            0.40 * lexical_score
            + 0.35 * semantic_score
            + 0.15 * freshness_score
            + 0.10 * citation_context
            + exact_boost,
            4,
        )

        snip_info = extract_highlighted_snippet(w.get("abstract") or "", all_highlight_terms)
        enriched = dict(w)
        enriched["snippet"] = snip_info["snippet"]
        enriched["matched_terms"] = snip_info["matched_terms"]
        enriched["ranking_signals"] = {
            "hybrid_score": hybrid_score,
            "lexical_bm25": lexical_score,
            "semantic_similarity": semantic_score,
            "freshness": freshness_score,
            "citation_context": citation_context,
            "exact_match_boost": round(exact_boost, 4),
        }
        scored_works.append(enriched)

    scored_works.sort(key=lambda x: x["ranking_signals"]["hybrid_score"], reverse=True)
    return scored_works


async def hybrid_search(
    db: Session | None,
    raw_query: str,
    search_scope: str = "all",
    filters: dict[str, Any] | None = None,
    sort: str = "hybrid",
    page: int = 1,
    per_page: int = 20,
) -> dict[str, Any]:
    """Execute Google-grade hybrid scholarly search with query understanding, FTS5 + live retrieval, and explainable ranking."""
    t0 = time.perf_counter()
    filters = dict(filters or {})
    parsed = parse_scholarly_query(raw_query)

    # Merge parsed field operators into filters
    ff = parsed["field_filters"]
    if ff.get("year_from") and not filters.get("year_from"):
        filters["year_from"] = ff["year_from"]
    if ff.get("year_to") and not filters.get("year_to"):
        filters["year_to"] = ff["year_to"]
    if ff.get("doi"):
        search_scope = "doi"
    if ff.get("title") and search_scope == "all":
        search_scope = "title"

    effective_query = ff.get("doi") or parsed["clean_terms"] or raw_query
    synonyms = expand_biomedical_synonyms(effective_query)
    spell_suggestion = suggest_spelling(effective_query)

    # Live OpenAlex retrieval
    oa_sort = "relevance_score:desc" if sort == "hybrid" else sort
    live_res = await openalex.search_works(
        db,
        query=effective_query,
        search_scope=search_scope,
        filters=filters,
        sort=oa_sort,
        page=page,
        per_page=per_page,
    )
    live_works = live_res.get("results") or []

    # Incrementally index live works into local FTS5
    index_works_incremental(live_works)

    # Local FTS5 supplement (helpful for synonym hits & BM25 scoring)
    fts_hits = search_local_fts(" ".join([effective_query] + synonyms), limit=15)
    fts_score_map = {w["id"]: sc for w, sc in fts_hits}

    # If live returned 0 results and we have a spelling suggestion or synonyms, auto-fallback
    if not live_works and spell_suggestion:
        fallback_res = await openalex.search_works(
            db,
            query=spell_suggestion,
            search_scope=search_scope,
            filters=filters,
            sort=oa_sort,
            page=1,
            per_page=per_page,
        )
        live_works = fallback_res.get("results") or []
        index_works_incremental(live_works)

    combined = deduplicate_works(live_works)
    if sort == "hybrid":
        ranked = rerank_hybrid(combined, raw_query, synonyms, fts_scores=fts_score_map)
    else:
        ranked = rerank_hybrid(combined, raw_query, synonyms, fts_scores=fts_score_map)
        if sort == "cited_by_count:desc":
            ranked.sort(key=lambda x: x.get("cited_by_count") or 0, reverse=True)
        elif sort == "publication_date:desc":
            ranked.sort(key=lambda x: x.get("publication_year") or 0, reverse=True)

    related_queries = generate_related_queries(effective_query, ranked)
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    # Update metrics
    _SEARCH_METRICS["total_queries"] += 1
    if not ranked:
        _SEARCH_METRICS["zero_result_queries"] += 1
    n = _SEARCH_METRICS["total_queries"]
    _SEARCH_METRICS["avg_latency_ms"] = round(((_SEARCH_METRICS["avg_latency_ms"] * (n - 1)) + latency_ms) / n, 2)

    return {
        "total": live_res.get("total", len(ranked)),
        "page": page,
        "per_page": per_page,
        "latency_ms": latency_ms,
        "ranking_mode": sort,
        "parsed_query": parsed,
        "expanded_synonyms": synonyms,
        "did_you_mean": spell_suggestion,
        "related_queries": related_queries,
        "cached": live_res.get("cached", False),
        "results": ranked,
    }


def get_search_analytics() -> dict[str, Any]:
    """Return live search engine performance & indexing telemetry."""
    conn = _get_fts_conn()
    try:
        row = conn.execute("SELECT COUNT(*) FROM indexed_works").fetchone()
        _SEARCH_METRICS["indexed_works_count"] = int(row[0]) if row else 0
    finally:
        conn.close()
    return dict(_SEARCH_METRICS)
