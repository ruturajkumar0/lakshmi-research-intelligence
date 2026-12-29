"""Bibliometric analytics engine and VOSviewer/CSV export utilities."""
import asyncio
import csv
import io
from collections import Counter, defaultdict
from itertools import combinations
from typing import Any

from sqlalchemy.orm import Session

from ..providers import openalex


BIBLIOMETRIC_LIMITATIONS = [
    "Citation counts lag behind publication date; recent works (last 1-2 years) naturally have lower counts.",
    "OpenAlex coverage is strongest in STEM and English-language journals; regional humanities/non-indexed venues may be underrepresented.",
    "Raw citation counts vary widely across disciplines and should not be compared across fields without normalization.",
    "Author disambiguation and institutional affiliation matching rely on automated heuristics and ORCID/ROR linkage.",
]


def sanitize_csv_cell(value: Any) -> str:
    """Prevent CSV formula injection (=, +, -, @, tab, CR)."""
    s = "" if value is None else str(value)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


async def compute_bibliometrics(
    db: Session | None,
    query: str = "",
    filters: dict[str, Any] | None = None,
    sample_size: int = 50,
) -> dict[str, Any]:
    """Compute real-time bibliometric indicators from OpenAlex group_by and sample works."""
    filters = filters or {}

    years_task = openalex.group_works_by(db, "publication_year", query=query, filters=filters)
    oa_task = openalex.group_works_by(db, "open_access.oa_status", query=query, filters=filters)
    country_task = openalex.group_works_by(db, "authorships.institutions.country_code", query=query, filters=filters)
    type_task = openalex.group_works_by(db, "type", query=query, filters=filters)
    sample_task = openalex.search_works(
        db,
        query=query,
        filters=filters,
        sort="cited_by_count:desc",
        page=1,
        per_page=min(max(sample_size, 10), 100),
    )

    years_res, oa_res, country_res, type_res, sample_res = await asyncio.gather(
        years_task, oa_task, country_task, type_task, sample_task
    )

    works = sample_res.get("results") or []

    # Citation distribution buckets from sample
    buckets = {"0": 0, "1-9": 0, "10-49": 0, "50-199": 0, "200+": 0}
    author_stats: dict[str, dict[str, Any]] = {}
    inst_stats: dict[str, dict[str, Any]] = {}
    source_stats: dict[str, dict[str, Any]] = {}
    keyword_counter: Counter[str] = Counter()
    kw_cooccur: Counter[tuple[str, str]] = Counter()
    collab_edges: Counter[tuple[str, str]] = Counter()
    topic_by_year: dict[int, Counter[str]] = defaultdict(Counter)

    for w in works:
        c = w.get("cited_by_count") or 0
        if c == 0:
            buckets["0"] += 1
        elif c < 10:
            buckets["1-9"] += 1
        elif c < 50:
            buckets["10-49"] += 1
        elif c < 200:
            buckets["50-199"] += 1
        else:
            buckets["200+"] += 1

        # Source
        src = w.get("source")
        if src and src.get("display_name"):
            sname = src["display_name"]
            entry = source_stats.setdefault(sname, {"name": sname, "id": src.get("id"), "works": 0, "citations": 0})
            entry["works"] += 1
            entry["citations"] += c

        # Topic evolution
        yr = w.get("publication_year")
        topic = (w.get("primary_topic") or {}).get("display_name")
        if yr and topic:
            topic_by_year[yr][topic] += 1

        # Keywords & co-occurrence
        kws = sorted({k.strip() for k in (w.get("keywords") or []) if k and k.strip()})
        for k in kws:
            keyword_counter[k] += 1
        for a, b in combinations(kws[:8], 2):
            kw_cooccur[(a, b)] += 1

        # Authors & institutions + collaboration edges
        work_authors = []
        for auth in w.get("authors") or []:
            aname = auth.get("display_name")
            if not aname:
                continue
            work_authors.append(aname)
            a_entry = author_stats.setdefault(aname, {"name": aname, "id": auth.get("id"), "works": 0, "citations": 0})
            a_entry["works"] += 1
            a_entry["citations"] += c
            for inst in auth.get("institutions") or []:
                iname = inst.get("display_name")
                if iname:
                    i_entry = inst_stats.setdefault(iname, {"name": iname, "id": inst.get("id"), "country": inst.get("country_code"), "works": 0, "citations": 0})
                    i_entry["works"] += 1
                    i_entry["citations"] += c

        for a, b in combinations(sorted(set(work_authors[:6])), 2):
            collab_edges[(a, b)] += 1

    annual_trends = sorted(
        [
            {"year": int(g["key"]), "count": g["count"]}
            for g in (years_res.get("groups") or [])
            if str(g.get("key", "")).isdigit()
        ],
        key=lambda x: x["year"],
    )[-25:]

    oa_stats = [
        {"status": g.get("key_display_name") or g.get("key"), "count": g["count"]}
        for g in (oa_res.get("groups") or [])
    ]

    country_output = [
        {"country_code": (g.get("key_display_name") or g.get("key") or "").upper(), "count": g["count"]}
        for g in (country_res.get("groups") or [])[:20]
    ]

    work_types = [
        {"type": g.get("key_display_name") or g.get("key"), "count": g["count"]}
        for g in (type_res.get("groups") or [])[:12]
    ]

    top_authors = sorted(author_stats.values(), key=lambda x: (-x["works"], -x["citations"]))[:15]
    top_institutions = sorted(inst_stats.values(), key=lambda x: (-x["works"], -x["citations"]))[:15]
    top_sources = sorted(source_stats.values(), key=lambda x: (-x["works"], -x["citations"]))[:15]

    kw_nodes = [{"id": k, "label": k, "weight": cnt} for k, cnt in keyword_counter.most_common(25)]
    kw_node_set = {n["id"] for n in kw_nodes}
    kw_links = [
        {"source": a, "target": b, "weight": w}
        for (a, b), w in kw_cooccur.most_common(40)
        if a in kw_node_set and b in kw_node_set
    ]

    collab_links = [
        {"source": a, "target": b, "weight": w}
        for (a, b), w in collab_edges.most_common(35)
    ]

    topic_evolution = [
        {"year": yr, "topics": [{"topic": t, "count": cnt} for t, cnt in cnts.most_common(5)]}
        for yr, cnts in sorted(topic_by_year.items())[-12:]
    ]

    return {
        "total_matching_works": years_res.get("total", 0),
        "sample_analyzed": len(works),
        "annual_trends": annual_trends,
        "oa_stats": oa_stats,
        "country_output": country_output,
        "work_types": work_types,
        "citation_distribution": [{"bucket": k, "count": v} for k, v in buckets.items()],
        "top_authors": top_authors,
        "top_institutions": top_institutions,
        "top_sources": top_sources,
        "keyword_cooccurrence": {"nodes": kw_nodes, "edges": kw_links},
        "collaboration_network": {"edges": collab_links},
        "topic_evolution": topic_evolution,
        "limitations": BIBLIOMETRIC_LIMITATIONS,
    }


def export_works_csv(works: list[dict[str, Any]]) -> str:
    """Export normalized works to a formula-safe CSV string."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "id", "doi", "title", "publication_year", "type", "cited_by_count",
        "is_oa", "oa_status", "oa_url", "has_fulltext", "text_availability",
        "source_name", "primary_topic", "authors", "provider",
    ])
    for w in works:
        authors_str = "; ".join(a.get("display_name", "") for a in (w.get("authors") or []))
        writer.writerow([
            sanitize_csv_cell(w.get("id")),
            sanitize_csv_cell(w.get("doi")),
            sanitize_csv_cell(w.get("title")),
            sanitize_csv_cell(w.get("publication_year")),
            sanitize_csv_cell(w.get("type")),
            sanitize_csv_cell(w.get("cited_by_count")),
            sanitize_csv_cell(w.get("is_oa")),
            sanitize_csv_cell(w.get("oa_status")),
            sanitize_csv_cell(w.get("oa_url")),
            sanitize_csv_cell(w.get("has_fulltext")),
            sanitize_csv_cell(w.get("text_availability_label")),
            sanitize_csv_cell((w.get("source") or {}).get("display_name")),
            sanitize_csv_cell((w.get("primary_topic") or {}).get("display_name")),
            sanitize_csv_cell(authors_str),
            sanitize_csv_cell((w.get("provenance") or {}).get("provider", "openalex")),
        ])
    return buf.getvalue()


def export_vosviewer_csv(works: list[dict[str, Any]]) -> str:
    """Export VOSviewer-compatible bibliographic CSV (Authors, Title, Year, Source title, Cited by, DOI, Abstract, Author Keywords)."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Authors", "Title", "Year", "Source title", "Cited by",
        "DOI", "Link", "Abstract", "Author Keywords", "Open Access",
    ])
    for w in works:
        authors_str = ", ".join(a.get("display_name", "") for a in (w.get("authors") or []))
        kws = "; ".join(w.get("keywords") or [])
        writer.writerow([
            sanitize_csv_cell(authors_str),
            sanitize_csv_cell(w.get("title")),
            sanitize_csv_cell(w.get("publication_year")),
            sanitize_csv_cell((w.get("source") or {}).get("display_name")),
            sanitize_csv_cell(w.get("cited_by_count")),
            sanitize_csv_cell(w.get("doi")),
            sanitize_csv_cell(w.get("openalex_url") or w.get("doi_url")),
            sanitize_csv_cell(w.get("abstract")),
            sanitize_csv_cell(kws),
            sanitize_csv_cell("Open Access" if w.get("is_oa") else ""),
        ])
    return buf.getvalue()
