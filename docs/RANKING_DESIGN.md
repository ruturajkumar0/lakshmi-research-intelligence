# Query Ranking & Explainability Design (`RANKING_DESIGN.md`)

**Implementation:** `lri/backend/app/services/search_engine.py` (`rerank_hybrid`)

---

## 1. Hybrid Scoring Formula

Every candidate work $w$ is scored with five transparent, bounded signals:

$$\text{hybrid\_score}(w) = 0.40 \cdot \text{lexical\_bm25}(w) + 0.35 \cdot \text{semantic\_sim}(w) + 0.15 \cdot \text{freshness}(w) + 0.10 \cdot \text{citation\_context}(w) + \text{exact\_boost}(w)$$

| Signal | Range | Computation |
|---|---|---|
| `lexical_bm25` | `[0.0, 1.0]` | Weighted SQLite FTS5 `bm25(works_fts, 4.0, 3.0, 1.5, 1.5, 1.0, 2.0)` blended with exact query-token coverage across title and abstract. |
| `semantic_similarity` | `[0.0, 1.0]` | Cosine similarity between `TfidfVectorizer` + `TruncatedSVD` dense embeddings of the synonym-expanded query and `(title + abstract + keywords + topic)`. |
| `freshness` | `[0.0, 1.0]` | Exponential decay $\exp(-\text{age} / 12.0)$ favoring recent research without burying foundational classics. |
| `citation_context` | `[0.0, 1.0]` | Log-scaled $\min(1.0, \ln(1 + \text{cited\_by\_count}) / 11.0)$ weighted at `0.10` so citations provide context rather than overriding topical relevance. |
| `exact_match_boost` | `[0.0, 0.9]` | `+0.45` for exact DOI match, `+0.25` for exact query substring in title, `+0.20` per matched quoted phrase. |

---

## 2. Explainability in UI

Each result card (`WorkCard.tsx`) displays:
- Highlighted abstract snippet (`<mark>`) showing matched query & synonym tokens.
- Ranking breakdown line: `Rank X.XX · Lexical XX% · Semantic XX% · Freshness XX% · Exact Match Boost`.
- Citation count paired with retrieval date (`provenance.retrieved_at`).
