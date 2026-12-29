# Test Report — Lakshmi Research Intelligence (LRI)

**Test Date:** 2026-12-30  
**Backend Test Command:** `cd lri/backend && .venv/bin/pytest -v`  
**Frontend Build Command:** `cd lri/frontend && npm run build`

## Observed Results

### Backend (`pytest`: 8/8 PASSED in 8.37s)
1. `test_reconstruct_abstract` — PASSED (deterministic inverted index reconstruction)
2. `test_normalize_doi` — PASSED (DOI URL stripping and normalization)
3. `test_csv_injection_sanitization` — PASSED (`=`, `+`, `-`, `@` prefix escaping)
4. `test_deduplicate_works` — PASSED (DOI deduplication and provenance/abstract merging)
5. `test_nl_query_parser_and_abstract_analysis` — PASSED (year range, OA filter extraction, abstract signal parsing)
6. `test_auth_collections_saved_papers_and_reviews` — PASSED (JWT auth, collections, saved papers, review project creation)
7. `test_live_openalex_discovery_analytics_and_ai` — PASSED (live OpenAlex `/works`, `/works/{id}`, `/authors`, `/analytics/bibliometrics`, `/ai/ask`, `/discovery/federated`, CSV & VOSviewer exports)
8. `test_review_import_screening_and_exports` — PASSED (multi-provider review import, deduplication, screening stage transition, RIS export)

### Frontend (`tsc -b && vite build`: PASSED in 2.10s)
- Zero TypeScript errors; production bundle generated in `lri/frontend/dist/`.
