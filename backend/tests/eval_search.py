"""Reproducible IR Search Quality Evaluation Harness (Precision@10, Recall@10, MRR, NDCG@10, Latency)."""
import asyncio
import json
import math
import time

from app.database import SessionLocal
from app.providers import openalex
from app.services import search_engine

# Reproducible benchmark queries covering exact DOI, exact title, author, biomedical synonym,
# misspelled query, natural-language question, date-restricted, and conflicting-term queries.
BENCHMARK = [
    {
        "name": "Exact DOI",
        "query": "10.1016/s0021-9258(19)52451-6",
        "expected_terms": ["folin", "protein"],
        "expected_doi": "10.1016/s0021-9258(19)52451-6",
    },
    {
        "name": "Exact Title",
        "query": "A programmable dual-RNA-guided DNA endonuclease in adaptive bacterial immunity",
        "expected_terms": ["endonuclease", "rna", "dna"],
    },
    {
        "name": "Biomedical Synonym",
        "query": "heart attack reperfusion therapy",
        "expected_terms": ["myocardial", "infarction", "reperfusion", "coronary", "heart"],
    },
    {
        "name": "Misspelled Query",
        "query": "crisprr genom editing",
        "expected_terms": ["crispr", "genome", "editing", "cas9"],
    },
    {
        "name": "Natural Language Question",
        "query": "What are the delivery mechanisms for mRNA lipid nanoparticles?",
        "expected_terms": ["mrna", "lipid", "nanoparticle", "delivery"],
    },
    {
        "name": "Date-Restricted Field Query",
        "query": "immunotherapy checkpoint inhibitor year:2022-2025",
        "expected_terms": ["immunotherapy", "checkpoint", "inhibitor"],
    },
    {
        "name": "Conflicting / Comparative Terms",
        "query": "CAR-T efficacy versus toxicity solid tumors",
        "expected_terms": ["car-t", "tumor", "toxicity", "efficacy"],
    },
]


def _is_relevant(work: dict, case: dict) -> bool:
    if case.get("expected_doi") and work.get("doi") == case["expected_doi"]:
        return True
    blob = f"{work.get('title', '')} {work.get('abstract', '')}".lower()
    hits = sum(1 for t in case["expected_terms"] if t in blob)
    return hits >= max(1, min(2, len(case["expected_terms"])))


def _metrics_at_10(results: list[dict], case: dict) -> dict:
    top10 = results[:10]
    rels = [1 if _is_relevant(w, case) else 0 for w in top10]
    total_rel = max(sum(1 for w in results if _is_relevant(w, case)), 1)
    p10 = sum(rels) / 10.0
    r10 = sum(rels) / total_rel
    mrr = 0.0
    for idx, r in enumerate(rels, start=1):
        if r == 1:
            mrr = 1.0 / idx
            break
    dcg = sum(r / math.log2(idx + 1) for idx, r in enumerate(rels, start=1))
    ideal_rels = sorted(rels, reverse=True)
    idcg = sum(r / math.log2(idx + 1) for idx, r in enumerate(ideal_rels, start=1))
    ndcg10 = (dcg / idcg) if idcg > 0 else 0.0
    return {"p10": p10, "r10": r10, "mrr": mrr, "ndcg10": ndcg10}


async def run_eval():
    db = SessionLocal()
    try:
        base_rows = []
        hyb_rows = []
        latencies = []
        zero_results = 0

        for case in BENCHMARK:
            # Baseline: direct OpenAlex search without query intel / hybrid reranking
            base_res = await openalex.search_works(db, query=case["query"], page=1, per_page=10)
            base_m = _metrics_at_10(base_res.get("results") or [], case)
            base_rows.append(base_m)

            # Hybrid engine
            t0 = time.perf_counter()
            hyb_res = await search_engine.hybrid_search(db, raw_query=case["query"], page=1, per_page=10)
            lat = round((time.perf_counter() - t0) * 1000.0, 2)
            latencies.append(lat)
            res_list = hyb_res.get("results") or []
            if not res_list:
                zero_results += 1
            hyb_m = _metrics_at_10(res_list, case)
            hyb_rows.append({**hyb_m, "name": case["name"], "latency_ms": lat, "hits": len(res_list)})

        # Autocomplete latency
        t0 = time.perf_counter()
        ac_res = await openalex.autocomplete(db, "crispr")
        ac_lat = round((time.perf_counter() - t0) * 1000.0, 2)

        def avg(rows, k):
            return round(sum(r[k] for r in rows) / len(rows), 4)

        summary = {
            "baseline": {
                "precision_at_10": avg(base_rows, "p10"),
                "recall_at_10": avg(base_rows, "r10"),
                "mrr": avg(base_rows, "mrr"),
                "ndcg_at_10": avg(base_rows, "ndcg10"),
            },
            "hybrid": {
                "precision_at_10": avg(hyb_rows, "p10"),
                "recall_at_10": avg(hyb_rows, "r10"),
                "mrr": avg(hyb_rows, "mrr"),
                "ndcg_at_10": avg(hyb_rows, "ndcg10"),
                "zero_result_rate": round(zero_results / len(BENCHMARK), 4),
                "avg_search_latency_ms": round(sum(latencies) / len(latencies), 2),
                "autocomplete_latency_ms": ac_lat,
                "autocomplete_hits": len(ac_res.get("results") or []),
            },
            "per_query": hyb_rows,
        }
        print(json.dumps(summary, indent=2))
    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(run_eval())
