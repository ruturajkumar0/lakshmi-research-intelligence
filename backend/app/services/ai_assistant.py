"""AI Research Intelligence service with strict separation of verified metadata vs. generated interpretation."""
import re
from typing import Any

import httpx
from sqlalchemy.orm import Session

from ..config import get_settings
from ..providers import openalex

settings = get_settings()


def parse_natural_language_query(nl_query: str) -> dict[str, Any]:
    """Translate a natural-language scholarly question into structured OpenAlex query + filters."""
    text = nl_query.strip()
    filters: dict[str, Any] = {}

    # Detect year range e.g. "2020 to 2025", "2021-2024", "since 2022", "after 2020"
    range_m = re.search(r"\b(19\d{2}|20\d{2})\s*(?:to|-|–)\s*(19\d{2}|20\d{2})\b", text, re.I)
    since_m = re.search(r"\b(?:since|from|after)\s+(19\d{2}|20\d{2})\b", text, re.I)
    last_n_m = re.search(r"\blast\s+(\d+)\s+years?\b", text, re.I)

    if range_m:
        filters["year_from"] = int(range_m.group(1))
        filters["year_to"] = int(range_m.group(2))
    elif since_m:
        filters["year_from"] = int(since_m.group(1))
    elif last_n_m:
        n = min(int(last_n_m.group(1)), 30)
        filters["year_from"] = 2026 - n

    if re.search(r"\b(open\s*access|oa\s+only|free\s+full\s*text)\b", text, re.I):
        filters["is_oa"] = True
    if re.search(r"\b(full\s*text\s+indexed|with\s+full\s*text)\b", text, re.I):
        filters["has_fulltext"] = True
    if re.search(r"\b(highly\s+cited|top\s+cited|influential)\b", text, re.I):
        filters["min_citations"] = 50

    # Strip boilerplate question phrases to isolate core scientific terms
    cleaned = re.sub(
        r"\b(find|show|search|papers?|articles?|studies|research|about|on|regarding|from|since|after|between|open\s*access|highly\s+cited|recent|latest|last\s+\d+\s+years?|what\s+are|how\s+does|summarize|trends?\s+in)\b",
        " ",
        text,
        flags=re.I,
    )
    cleaned = re.sub(r"\b(19\d{2}|20\d{2})\b", " ", cleaned)
    cleaned = re.sub(r"[^\w\s\-]", " ", cleaned)
    cleaned_query = " ".join(cleaned.split()) or text

    return {
        "original_query": nl_query,
        "extracted_search_terms": cleaned_query,
        "inferred_filters": filters,
    }


def analyze_abstract_structure(title: str, abstract: str) -> dict[str, Any]:
    """Extract structured signals (objective, methods, findings, limitations) from a real abstract."""
    if not abstract:
        return {
            "status": "no_abstract_available",
            "sentence_count": 0,
            "objective_signals": [],
            "method_signals": [],
            "finding_signals": [],
            "limitation_signals": [],
            "concise_summary": "No abstract was provided by the upstream metadata provider.",
            "summary": "No abstract was provided by the upstream metadata provider.",
            "key_sentences": [],
        }
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", abstract) if len(s.strip()) > 15]
    objective = [s for s in sentences if re.search(r"\b(aim|objective|purpose|investigate|examine|evaluate|study)\b", s, re.I)]
    methods = [s for s in sentences if re.search(r"\b(method|cohort|trial|randomized|retrospective|assay|model|dataset|we used|measured|analyzed)\b", s, re.I)]
    findings = [s for s in sentences if re.search(r"\b(result|found|demonstrat|showed|observ|significant|increas|reduc|associat|conclud)\b", s, re.I)]
    limitations = [s for s in sentences if re.search(r"\b(limit|caveat|further\s+research|small\s+sample|bias|uncertain)\b", s, re.I)]

    return {
        "status": "analyzed_from_verified_abstract",
        "sentence_count": len(sentences),
        "objective_signals": objective[:2],
        "method_signals": methods[:2],
        "finding_signals": findings[:3],
        "limitation_signals": limitations[:2],
        "concise_summary": " ".join(sentences[:3]) if sentences else abstract[:350],
    }


async def _optional_llm_synthesis(prompt: str) -> str | None:
    """Call OpenAI if OPENAI_API_KEY is configured; otherwise return None for deterministic synthesis."""
    if not settings.openai_api_key:
        return None
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                json={
                    "model": settings.openai_model,
                    "temperature": 0.2,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "You are the Lakshmi Research Intelligence AI assistant. "
                                "Answer strictly using the provided scholarly works. Cite works by [W-ID / DOI]. "
                                "Never invent citations, metrics, or findings. Clearly separate verified facts from interpretation."
                            ),
                        },
                        {"role": "user", "content": prompt},
                    ],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]
    except Exception:
        return None


async def answer_research_question(
    db: Session | None,
    question: str,
    mode: str = "qa",
    max_sources: int = 8,
) -> dict[str, Any]:
    """Run evidence-grounded scholarly Q&A, trend synthesis, or gap exploration."""
    parsed = parse_natural_language_query(question)
    search_res = await openalex.search_works(
        db,
        query=parsed["extracted_search_terms"],
        filters=parsed["inferred_filters"],
        sort="cited_by_count:desc" if mode in ("trends", "gaps") else "relevance_score:desc",
        page=1,
        per_page=max_sources,
    )
    works = search_res.get("results") or []
    cited_works = [
        {
            "id": w["id"],
            "title": w["title"],
            "year": w.get("publication_year"),
            "doi": w.get("doi"),
            "doi_url": w.get("doi_url"),
            "cited_by_count": w.get("cited_by_count", 0),
            "source": (w.get("source") or {}).get("display_name"),
            "is_oa": w.get("is_oa", False),
            "has_abstract": w.get("has_abstract", False),
        }
        for w in works
    ]

    # Build verified facts from metadata
    total_matches = search_res.get("total", 0)
    oa_count = sum(1 for w in works if w.get("is_oa"))
    years = [w["publication_year"] for w in works if w.get("publication_year")]
    topics = {}
    for w in works:
        t = (w.get("primary_topic") or {}).get("display_name")
        if t:
            topics[t] = topics.get(t, 0) + 1
    top_topics = sorted(topics.items(), key=lambda x: -x[1])[:5]

    verified_facts = [
        f"LRI Core Graph returned {total_matches:,} matching works for query terms '{parsed['extracted_search_terms']}'.",
        f"Top {len(works)} retrieved works span {min(years) if years else 'N/A'}–{max(years) if years else 'N/A'}, with {oa_count}/{len(works)} open access.",
    ]
    if top_topics:
        verified_facts.append("Dominant primary topics: " + ", ".join(f"{t} ({c})" for t, c in top_topics) + ".")

    # Try optional LLM if configured, else deterministic evidence-grounded synthesis
    context_lines = []
    for w in works[:6]:
        abs_snip = (w.get("abstract") or "No abstract available.")[:450]
        context_lines.append(f"[{w['id']} | DOI:{w.get('doi') or 'N/A'} | {w.get('publication_year')}] {w['title']}: {abs_snip}")

    llm_text = await _optional_llm_synthesis(
        f"Mode: {mode}\nQuestion: {question}\n\nVerified Works:\n" + "\n".join(context_lines)
    )

    if llm_text:
        interpretation = llm_text
        synthesis_engine = f"llm:{settings.openai_model}"
    else:
        synthesis_engine = "deterministic_evidence_synthesis"
        if not works:
            interpretation = "No matching scholarly works were found for this query. Try broadening your search terms or removing restrictive year filters."
        elif mode == "gaps":
            no_abs = sum(1 for w in works if not w.get("has_abstract"))
            closed = len(works) - oa_count
            interpretation = (
                f"Based on the top {len(works)} retrieved works, research concentrates in "
                f"{', '.join(t for t, _ in top_topics[:3]) or 'the primary query domain'}. "
                f"Potential evidence gaps observed in metadata: {closed} of {len(works)} top works are closed-access, "
                f"and {no_abs} lack indexed abstracts, which may limit automated full-text synthesis. "
                f"Reviewing recent works from {max(years) if years else 'recent years'} alongside lower-cited emerging studies is recommended."
            )
        else:
            lead = next((w for w in works if w.get("abstract")), works[0])
            lead_abs = analyze_abstract_structure(lead["title"], lead.get("abstract", ""))
            summary_text = lead_abs.get("concise_summary") or "No abstract available for the top retrieved works."
            interpretation = (
                f"Key evidence from {len(works)} retrieved scholarly works (led by '{lead['title']}' [{lead['id']}, {lead.get('publication_year')}, "
                f"{lead.get('cited_by_count', 0)} citations]): {summary_text}"
            )

    return {
        "mode": mode,
        "parsed_query": parsed,
        "synthesis_engine": synthesis_engine,
        "verified_metadata": {
            "total_matching_works": total_matches,
            "verified_facts": verified_facts,
            "top_topics": [{"topic": t, "count": c} for t, c in top_topics],
        },
        "ai_interpretation": interpretation,
        "epistemic_notice": "Verified metadata and citation counts come directly from indexed scholarly records. Generated interpretations must be cross-checked against primary sources.",
        "cited_works": cited_works,
    }


async def compare_entities(
    db: Session | None,
    entity_type: str,
    entity_ids: list[str],
) -> dict[str, Any]:
    """Compare two or more OpenAlex authors or institutions side-by-side."""
    profiles = []
    for eid in entity_ids[:4]:
        ent = await openalex.get_entity(db, entity_type, eid)
        profiles.append({
            "id": ent["id"],
            "display_name": ent["display_name"],
            "works_count": ent["works_count"],
            "cited_by_count": ent["cited_by_count"],
            "h_index": (ent.get("summary_stats") or {}).get("h_index"),
            "i10_index": (ent.get("summary_stats") or {}).get("i10_index"),
            "country_code": ent.get("country_code"),
            "counts_by_year": ent.get("counts_by_year", [])[:10],
        })
    return {
        "entity_type": entity_type,
        "profiles": profiles,
        "epistemic_notice": "All comparison metrics are retrieved directly from indexed scholarly entity records.",
    }
