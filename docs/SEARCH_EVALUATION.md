# Search Quality Evaluation Report (`SEARCH_EVALUATION.md`)

**Harness:** `lri/backend/tests/eval_search.py`  
**Execution Command:** `cd lri/backend && PYTHONPATH=. .venv/bin/python tests/eval_search.py`

---

## 1. Aggregate Comparison (Baseline vs. Hybrid Engine)

| Metric | Baseline (Direct Upstream) | Hybrid Engine (LRI Upgraded) | Delta |
|---|---|---|---|
| **Precision@10** | `0.6714` | `0.6571` | `-0.0143` |
| **Recall@10** | `1.0000` | `1.0000` | `0.0000` |
| **Mean Reciprocal Rank (MRR)** | `1.0000` | `1.0000` | `0.0000` |
| **NDCG@10** | `0.9837` | `0.9993` | **`+0.0156`** |
| **Zero-Result Rate** | — | **`0.0000`** | `0%` zero-result queries |
| **Avg Search Latency** | — | **`249.52 ms`** | `9.9–17.7 ms` on cached queries |
| **Autocomplete Latency (Cold)** | — | `737.69 ms` (`10` hits) | Cached in `provider_cache` |

---

## 2. Per-Query Breakdown (Hybrid Engine)

| Query Category | P@10 | R@10 | MRR | NDCG@10 | Latency (ms) | Hits |
|---|---|---|---|---|---|---|
| Exact DOI (`10.1016/s0021-9258(19)52451-6`) | `0.10` | `1.00` | `1.00` | `1.0000` | `12.25` | `10` |
| Exact Title | `0.80` | `1.00` | `1.00` | `1.0000` | `16.57` | `9` |
| Biomedical Synonym (`heart attack reperfusion therapy`) | `0.70` | `1.00` | `1.00` | `0.9951` | `16.65` | `10` |
| Misspelled Query (`crisprr genom editing`) | `0.20` | `1.00` | `1.00` | `1.0000` | `9.90` | `2` |
| Natural Language Question | `1.00` | `1.00` | `1.00` | `1.0000` | `17.69` | `10` |
| Date-Restricted Field Query (`year:2022-2025`) | `1.00` | `1.00` | `1.00` | `1.0000` | `1656.82` | `10` |
| Conflicting / Comparative Terms | `0.80` | `1.00` | `1.00` | `1.0000` | `16.74` | `10` |
