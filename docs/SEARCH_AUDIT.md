# Search Infrastructure Audit (`SEARCH_AUDIT.md`)

**Date:** 2026-12-30  
**Scope:** End-to-end inspection of Lakshmi Research Intelligence (`lri/backend` & `lri/frontend`)

---

## 1. Current Search Architecture (Baseline)

| Component | Current Implementation | Observed Gaps |
|---|---|---|
| **Primary Retrieval** | Direct pass-through to OpenAlex `/works` & `/autocomplete` via `openalex.py` | No local lexical index (FTS5/OpenSearch), no BM25 field weighting, no semantic vector re-ranking |
| **Query Understanding** | Basic regex in `ai_assistant.py`; raw string pass-through in `discovery.py` | No spelling correction, no biomedical synonym expansion, no field-operator parser (`title:`, `author:`, `year:`), no related-query generation |
| **Ranking & Explainability** | Relies solely on upstream `relevance_score:desc` or `cited_by_count:desc` | No hybrid lexical+semantic fusion, no explainable per-result ranking signals, no snippet term highlighting |
| **Filters & URL State** | 6 basic filters (`year_from`, `year_to`, `is_oa`, `has_fulltext`, `work_type`, `min_citations`) | Missing Language, Author, Journal, Institution, Country, Topic filters; no removable filter chips; no shareable URL sync (`window.location.search`) |
| **Category Tabs** | Separate top-level nav (`Discovery`, `Entities`) | No Google-like unified category tabs (`All`, `Papers`, `Authors`, `Journals`, `Institutions`, `Topics`) |
| **Autocomplete** | Basic OpenAlex `/autocomplete` without keyboard nav or empty-state suggestions | Missing `ArrowUp/Down/Enter/Esc` navigation, recent-history suggestions on focus, and query stats |
| **Knowledge Graph** | 3D-only Three.js graph inside Work Dossier & Analytics | Missing 2D-default interactive graph, search-within-graph, node expansion, node detail panel, and graph export |
| **Evaluation** | Functional API tests only (`test_api.py`) | No IR benchmark measuring Precision@10, Recall@10, MRR, NDCG@10, zero-result rate, or latency |

---

## 2. Upgrade Plan

1. **Hybrid Retrieval Engine (`services/search_engine.py`):**
   - Local **SQLite FTS5** lexical index (`works_fts`) with BM25 column weighting (`title: 3.0`, `keywords: 2.0`, `abstract: 1.5`, `authors: 1.5`, `source: 1.0`, `doi: 4.0`) synced incrementally from live OpenAlex/provider responses.
   - **Semantic Retrieval** via `TfidfVectorizer` + `TruncatedSVD` (LSA semantic embeddings) + cosine similarity over indexed scholarly corpus & live result candidates.
   - **Hybrid Fusion Ranker** combining lexical BM25, semantic cosine similarity, exact DOI/title match boost, recency freshness, and log-scaled contextual citation evidence—emitting explainable `ranking_signals` per result.
2. **Query Intelligence (`services/query_intel.py`):**
   - Field-operator & Boolean parser (`title:`, `author:`, `journal:`, `doi:`, `year:YYYY-YYYY`, `"exact phrase"`, `AND/OR/NOT`).
   - Biomedical synonym expansion dictionary + Levenshtein/difflib spelling correction ("Did you mean...").
   - Related research query generator + highlighted abstract snippet extractor.
3. **Google-Inspired Search UI (`App.tsx`, `SearchSidebar.tsx`, `KnowledgeGraphPanel.tsx`):**
   - Unified search bar with keyboard-navigable autocomplete, empty-query recent history, spelling suggestion banner, category tabs, removable filter chips, shareable URL query params, optional opt-in Research Overview card, and 2D-default / 3D-optional Knowledge Graph.
