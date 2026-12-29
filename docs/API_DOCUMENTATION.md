# LRI API Documentation

Base URL (local): `http://127.0.0.1:8000`  
Interactive OpenAPI Docs: `http://127.0.0.1:8000/docs`

## Health & Auth
- `GET /api/v1/health` — Service health & credential status
- `POST /api/v1/auth/register` — Register researcher account
- `POST /api/v1/auth/login` — Authenticate and receive JWT bearer token
- `GET /api/v1/auth/me` — Current user profile

## Discovery & Multi-Provider Integration
- `GET /api/v1/discovery/works` — Hybrid lexical+semantic search (`q`, `scope`, `sort=hybrid|cited_by_count:desc|publication_date:desc`, `page`, `per_page`, `year_from`, `year_to`, `is_oa`, `has_fulltext`, `work_type`, `country_code`, `language`, `min_citations`) returning `did_you_mean`, `expanded_synonyms`, `related_queries`, `snippet`, `matched_terms`, and `ranking_signals`
- `GET /api/v1/discovery/autocomplete` — Real-time debounced entity & work autocomplete
- `GET /api/v1/discovery/suggestions` — Empty-query suggestions (recent user history + live high-impact topics)
- `GET /api/v1/discovery/search/analytics` — Live search latency, zero-result rate, and FTS5 index count
- `GET /api/v1/discovery/works/export/csv` — Formula-safe CSV export
- `GET /api/v1/discovery/works/{work_id}` — Work dossier + incoming citing works
- `GET /api/v1/discovery/entities/{entity_type}` — Search `authors`, `sources`, `institutions`, `topics`, `publishers`, `funders`
- `GET /api/v1/discovery/entities/{entity_type}/{entity_id}` — Entity dossier + top cited works
- `GET /api/v1/discovery/federated` — Concurrent multi-provider search & DOI deduplication (`openalex,europepmc,crossref,pubmed,datacite`)
- `GET /api/v1/discovery/enrich/unpaywall/{doi}`, `/enrich/orcid/{orcid_id}`, `/enrich/ror?q=...`

## Bibliometric Analytics
- `GET /api/v1/analytics/bibliometrics` — Annual trends, OA stats, country output, citation distribution, top entities, keyword co-occurrence, collaboration edges, limitations
- `GET /api/v1/analytics/export/vosviewer` — VOSviewer-compatible bibliographic CSV

## AI Research Intelligence
- `POST /api/v1/ai/ask` — Citation-backed Q&A, trend identification, gap exploration (`mode`: `qa | trends | gaps | topics`)
- `POST /api/v1/ai/analyze-abstract` — Structured signal extraction from verified abstracts
- `POST /api/v1/ai/compare` — Side-by-side author/institution comparison

## Workspace & Systematic Review Studio (Auth Required)
- `GET/POST /api/v1/collections`, `GET/POST/DELETE /api/v1/saved-papers`, `GET /api/v1/history`, `GET/POST/DELETE /api/v1/alerts`, `POST /api/v1/alerts/{id}/run`
- `GET/POST /api/v1/reviews/projects`, `GET /api/v1/reviews/projects/{id}`
- `POST /api/v1/reviews/projects/{id}/import` — Federated import + deduplication
- `POST /api/v1/reviews/records/{id}/screen` — Title/abstract & full-text screening + conflict tracking
- `PUT /api/v1/reviews/records/{id}/extraction` — Study characteristics extraction
- `GET /api/v1/reviews/projects/{id}/export/csv` & `/export/ris`
