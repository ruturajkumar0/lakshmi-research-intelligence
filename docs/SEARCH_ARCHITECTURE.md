# Search Architecture — Lakshmi Research Intelligence (LRI)

**Date:** 2026-12-30

---

## 1. End-to-End Retrieval Pipeline

```
User Query (UI Search Bar + Keyboard Autocomplete + URL Params)
   │  (Debounced 220ms + AbortController cancellation)
   ▼
Query Intelligence Layer (services/query_intel.py)
   ├── Field Operator Parser (title:, author:, journal:, doi:, year:YYYY-YYYY, "phrase")
   ├── Biomedical Synonym Expander (18 curated clinical/biotech synonym groups)
   └── Spelling Correction (difflib against scholarly vocabulary)
   │
   ▼
Hybrid Retrieval Engine (services/search_engine.py)
   ├── Upstream Live Graph Federation (providers/openalex.py + TTL cache)
   ├── Incremental Local Indexer -> SQLite FTS5 (works_fts + indexed_works)
   ├── Lexical BM25 Scorer (weighted: DOI 4.0, Title 3.0, Keywords 2.0, Abstract 1.5, Authors 1.5, Source 1.0)
   ├── Semantic Vector Scorer (TfidfVectorizer + TruncatedSVD cosine similarity)
   └── Explainable Hybrid Fusion Ranker + Snippet Highlighter
```

---

## 2. Frontend Search Experience (`lri/frontend/src/`)

- **Unified Category Tabs:** `Papers`, `Authors`, `Journals`, `Institutions`, `Topics`.
- **Keyboard-Navigable Autocomplete:** `ArrowUp`, `ArrowDown`, `Enter`, `Escape`, plus empty-query suggestions (recent history + live high-impact topics).
- **Shareable URLs & Filter Chips:** Query, category, scope, sort, and all filters (`year_from`, `year_to`, `is_oa`, `has_fulltext`, `work_type`, `country`, `lang`, `min_cit`) sync with `window.location.search` and render as removable chips.
- **2D-Default / 3D-Optional Knowledge Graph (`KnowledgeGraphPanel.tsx`):** ECharts force graph by default with search-within-graph, node type filtering, JSON export, and optional Three.js 3D exploration (`Graph3D.tsx`).
- **Optional Evidence Synthesis:** Opt-in "Synthesize Evidence Overview" button citing retrieved `[W...]` / DOI sources.
