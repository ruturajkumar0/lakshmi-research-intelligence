# End-to-End QA & Audit Report — Lakshmi Research Intelligence (LRI)

**Target URL:** `http://127.0.0.1:5173/` (Backend: `http://127.0.0.1:8000`)  
**Audit Method:** Real Google Chrome headless browser automation (Playwright) + Backend `pytest` suite + TypeScript/Vite production build  
**Audit Date:** 2026-12-30  
**Final Status:** **PASS** (`0` console errors, `0` page errors, `0` HTTP >=400 errors, `8/8` pytest passed)

---

## 1. Issues Discovered, Root Causes & Fixes Implemented

| # | Severity | Area / Component | Problem Observed | Root Cause | Fix Implemented |
|---|---|---|---|---|---|
| 1 | **Critical** | AI Assistant (`lri/backend/app/services/ai_assistant.py`) | `POST /api/v1/ai/ask` returned `500 Internal Server Error` (`KeyError: 'concise_summary'`) on queries whose top-ranked work lacked an abstract. | `analyze_abstract_structure()` omitted `concise_summary` when `abstract` was empty, and `answer_research_question()` unconditionally indexed `lead_abs['concise_summary']`. | Always include `concise_summary` in `analyze_abstract_structure()`, select the first retrieved work with an abstract as the synthesis lead, and use safe `.get()` fallback. |
| 2 | **Critical** | Work Dossier Modal (`lri/frontend/src/components/WorkDossierModal.tsx`) | Opening the Work Dossier modal after adding `useMemo` threw `Rendered more hooks than during the previous render`. | `useMemo` was placed below `if (!workId) return null;`, violating React's Rules of Hooks when `workId` transitioned from `null` to a work ID. | Moved `useMemo` above the early `if (!workId) return null;` guard. |
| 3 | **High** | Systematic Review Studio (`lri/frontend/src/components/ReviewStudioView.tsx`) | CSV and RIS export links used `<a href="/api/v1/reviews/projects/{id}/export/...">`, which did not attach the JWT `Authorization` header and failed with `401 Unauthorized`. | Browser navigation on `<a>` tags does not send `Bearer` tokens stored in `localStorage`. | Added `api.downloadWithAuth()` in `api.ts` using `fetch()` with `Authorization: Bearer <token>` and `Blob` download, and replaced the `<a>` tags with `<button>` handlers. |
| 4 | **High** | Discovery Search Autocomplete (`lri/backend/app/providers/openalex.py`, `lri/backend/app/routers/discovery.py`, `lri/frontend/src/App.tsx`) | Search bar lacked live typeahead/autocomplete suggestions. | No `/autocomplete` endpoint or debounced suggestion dropdown existed. | Added cached `GET /api/v1/discovery/autocomplete` backed by OpenAlex `/autocomplete` and a debounced dropdown in `App.tsx` allowing instant work inspection or query selection. |
| 5 | **Medium** | Discovery Export & Filters (`lri/frontend/src/App.tsx`) | `Export CSV` ignored active `yearFrom`, `yearTo`, and `isOa` filters; `Document Type` filter was not exposed in Advanced Filters. | Query string on the export link omitted filter parameters and `workType` state was missing. | Added `workType` filter (`article`, `review`, `preprint`, `book-chapter`, `dataset`) and propagated active filters to the CSV export URL. |
| 6 | **Medium** | Review Studio Screening (`lri/frontend/src/components/ReviewStudioView.tsx`) | No stage filter tabs for screening queues (`all`, `title_abstract`, `full_text`, `included`, `excluded`). | Records list rendered all non-duplicate items without stage filtering. | Added stage filter pills above the screening queue. |
| 7 | **Low** | Browser Console (`lri/frontend/index.html`) | Initial page load logged a `404 Not Found` for `/favicon.ico`. | No favicon link was defined in `index.html`. | Added an inline SVG data-URI favicon for LRI. |

---

## 2. Analytical 3D Visualizations Implemented (Three.js)

Built [Graph3D.tsx](file:///Users/riturajmishra/Projects/jph-mps-standalone/lri/frontend/src/components/Graph3D.tsx) using `three` + `OrbitControls` with deterministic 3D force-directed layout, raycast hover tooltips, camera reset, and click-to-inspect interaction:

1. **3D Citation Network** inside [WorkDossierModal.tsx](file:///Users/riturajmishra/Projects/jph-mps-standalone/lri/frontend/src/components/WorkDossierModal.tsx):
   - Displays the target work (center), incoming citing works (teal), and outgoing referenced works (amber) in 3D space; clicking any OpenAlex `W...` node navigates directly to that work's dossier.
2. **3D Scientific Knowledge & Collaboration Graph** inside [AnalyticsView.tsx](file:///Users/riturajmishra/Projects/jph-mps-standalone/lri/frontend/src/components/AnalyticsView.tsx):
   - Toggleable between **Keyword Co-occurrence Network** and **Author Collaboration Network** computed from the analyzed OpenAlex corpus.

---

## 3. Final Verification Results (Observed After All Fixes)

### Chrome Browser End-to-End Audit (`1440x900` Desktop & `390x844` Mobile)
- **Console Errors:** `0`
- **Uncaught Page Errors:** `0`
- **HTTP >=400 Responses:** `0`
- **Homepage & Discovery:** `15` live OpenAlex works rendered; `Desktop Overflow: false`; `Mobile Overflow: false`
- **Filtered Search:** `15` works returned with `year_from=2022` and `title_and_abstract` scope
- **Work Dossier Modal:** Opened cleanly with `AI Structured Breakdown` + `3D Citation Network`
- **Auth Sign-In & Workspace:** Authenticated as `researcher@lakshmibiosciences.com`; saved papers & collections verified
- **Entities Tab:** `25` interactive entity/tab controls rendered
- **Multi-Provider Federated Search:** `37` deduplicated works returned across OpenAlex, Europe PMC, Crossref, PubMed, DataCite
- **Analytics Tab:** `5` canvases rendered (4 ECharts + 1 Three.js 3D Knowledge Graph)
- **AI Assistant:** `POST /api/v1/ai/ask` returned `200 OK` with `Verified Upstream Metadata` and traceable citations
- **Review Studio:** Authenticated CSV/RIS export buttons and stage filters verified
- **Dark Mode:** Toggled and verified (`html.dark` active)

### Automated Backend & Build Checks
- `cd lri/backend && .venv/bin/pytest -v`: **8/8 passed** in `0.39s`
- `cd lri/frontend && npm run build`: `tsc -b && vite build` **succeeded** in `2.66s`
