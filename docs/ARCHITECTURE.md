# Lakshmi Research Intelligence (LRI) — System Architecture

**Organization:** Lakshmi Biosciences (`research.lakshmibiosciences.com`)
**Version:** 1.0.0

---

## 1. High-Level Architecture

LRI is a decoupled full-stack scholarly intelligence platform residing in `/lri/` alongside the existing JPH MPS platform (which remains untouched).

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    React 18 + TypeScript + Tailwind CSS                 │
│  Design System (Light/Dark) • ECharts Visualizations • Keyboard Nav     │
│  Discovery • Entity Dossiers • Analytics • AI Assistant • Review Studio │
└───────────────────────────────────┬─────────────────────────────────────┘
                                    │ REST / JSON (JWT Auth + RBAC)
┌───────────────────────────────────▼─────────────────────────────────────┐
│                      FastAPI Backend (Python 3.14)                      │
│  Auth & RBAC • Rate Limiter • Structured Logging • Input Validation     │
├─────────────────┬─────────────────┬──────────────────┬──────────────────┤
│ Discovery &     │ Multi-Provider  │ Bibliometrics &  │ Systematic       │
│ AI Intelligence │ Adapter Layer   │ Export Engine    │ Review Studio    │
│ • NL → Query    │ • OpenAlex      │ • Annual Trends  │ • Strategies     │
│ • Summarizer    │ • Crossref      │ • Co-occurrence  │ • Deduplication  │
│ • Gap Analysis  │ • Europe PMC    │ • Networks       │ • Screening      │
│ • Comparisons   │ • PubMed / NCBI │ • VOSviewer CSV  │ • PRISMA 2020    │
│                 │ • ORCID/ROR/DC  │ • RIS / BibTeX   │ • Conflicts      │
└────────┬────────┴────────┬────────┴─────────┬────────┴─────────┬────────┘
         │                 │                  │                  │
┌────────▼─────────────────▼──────────────────▼──────────────────▼────────┐
│            SQLAlchemy ORM (SQLite local / PostgreSQL prod)              │
│   Users • Collections • SavedPapers • SearchHistory • Alerts            │
│   ReviewProjects • ReviewRecords • ScreeningDecisions • ProviderCache   │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Technology Choices & Production Portability

| Layer | Local / Standalone Default | Production Docker Compose |
|---|---|---|
| **Frontend** | React 18 + Vite + TypeScript + Tailwind CSS + ECharts | Nginx serving built static bundle |
| **Backend** | Python + FastAPI + Uvicorn | FastAPI + Gunicorn/Uvicorn workers |
| **Database** | SQLite (`lri/data/lri.db`) via SQLAlchemy 2.0 | PostgreSQL 16 (`DATABASE_URL=postgresql+psycopg://...`) |
| **Cache** | Persistent SQLite `provider_cache` + in-memory LRU | Redis 7 (`REDIS_URL=redis://...`) + DB provenance |
| **Search** | OpenAlex + multi-provider live federation + local FTS5/index | OpenSearch + live federation |
| **Security** | PBKDF2-SHA256 password hashing, HS256 JWT, RBAC, CORS, CSP headers, rate limiting | Same + TLS termination & secrets manager |

---

## 3. Data Provenance & Integrity Rules

1. **No Fabricated Data:** All scholarly records, counts, citations, and metrics come from live provider APIs or user-imported records.
2. **Inverted Index Reconstruction:** OpenAlex `abstract_inverted_index` is deterministically reconstructed into plain text with word-position sorting.
3. **Full-Text vs. Abstract Separation:** Every work carries `search_scope` (`metadata`, `abstract`, `fulltext_indexed`), `has_fulltext` (boolean), and `oa_url` (verified OA link). Abstracts are never labeled as full text.
4. **AI Epistemic Guardrails:** AI responses return `{ verified_facts: [...], cited_works: [...], interpretation: "...", confidence_note: "..." }` so users can always trace claims to DOIs/OpenAlex IDs.
5. **Systematic Review Integrity:** PRISMA counts are computed dynamically from actual screening decisions; the system never auto-approves eligibility or claims PRISMA compliance automatically.
