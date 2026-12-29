# OpenAlex & Scholarly Ecosystem Research Findings

**Project:** Lakshmi Research Intelligence (LRI) by Lakshmi Biosciences (`research.lakshmibiosciences.com`)
**Investigation Date:** 2026-12-30
**Verification Method:** Live API requests (`https://api.openalex.org/`, `https://help.openalex.org/llms.txt`, Crossref, Europe PMC, ROR v2) and official documentation review.

---

## 1. OpenAlex Platform & Scale (Live Verified)

| Entity | Endpoint | Live Count (Observed) | Primary Identifiers |
|---|---|---|---|
| **Works** | `/works` | 301,809,644 | OpenAlex `W...`, DOI, PMID, PMCID, arXiv |
| **Authors** | `/authors` | 101,835,079 | OpenAlex `A...`, ORCID |
| **Sources** | `/sources` | 295,050 | OpenAlex `S...`, ISSN-L, ISSN |
| **Institutions** | `/institutions` | 152,413 | OpenAlex `I...`, ROR |
| **Topics** | `/topics` | 4,516 | OpenAlex `T...` (Domain → Field → Subfield → Topic) |
| **Publishers** | `/publishers` | 18,320 | OpenAlex `P...` |
| **Funders** | `/funders` | 39,586 | OpenAlex `F...`, Crossref Funder ID |

---

## 2. API Mechanics, Pricing & Rate Limits (Live Observed)

1. **Daily Budget & API Key Model:**
   - Unauthenticated requests share a free daily budget (`$0.10/day` per IP) with `cost_usd` reported in `meta` (`0.0001` USD per standard list call, `0.001` USD per `group_by` call).
   - Free API keys (`$1.00/day`) are supported via `api_key=...` query parameter or `POST https://api.openalex.org/api-keys`.
   - Single-record lookups (`/works/W2741809807`) are **free**.
   - **Architectural Implication for LRI:** Aggressive response caching (SQLite/Redis TTL cache), field projection (`select=`), and rate-limit/retry handling are mandatory to protect the daily budget and keep latency low.

2. **Search vs. Filter Semantics:**
   - `search=<query>` on `/works` searches across titles, alternate titles, abstracts, full text (where indexed), and keywords, ranking by `relevance_score`.
   - Field-specific search filters are explicitly available and verified in `x_query`:
     - `title.search:` (metadata title only)
     - `abstract.search:` (abstract only)
     - `title_and_abstract.search:` (title + abstract)
     - `fulltext.search:` (includes parsed body text where `has_fulltext:true`)
   - Boolean operators (`AND`, `OR`, `NOT` uppercase) are supported in `search`.
   - **Author disambiguation:** Never pass author names into `works?search=`; resolve author IDs via `/authors?search=...` first, then filter `/works?filter=authorships.author.id:A...`.

3. **Full-Text Indexing (`has_fulltext`) vs. Abstract:**
   - OpenAlex stores abstracts as `abstract_inverted_index` (a word → positions map) rather than plain text, which must be reconstructed into readable prose.
   - `has_fulltext: true` indicates OpenAlex harvested and parsed body text (e.g., via Grobid TEI XML from OA PDFs).
   - `open_access` contains `{is_oa, oa_status, oa_url, any_repository_has_fulltext}`.
   - **LRI Compliance Rule:** LRI explicitly labels search scope (`metadata`, `abstract`, `fulltext_indexed`) and never labels an abstract as full text, nor redistributes copyrighted full-text PDFs.

4. **Pagination, Sorting & Grouping:**
   - Standard pagination: `page` & `per-page` (max 200 per page, up to 10,000 results).
   - Deep pagination: `cursor=*` and `next_cursor` for >10,000 records.
   - Sorting: `sort=cited_by_count:desc`, `publication_date:desc`, `relevance_score:desc`.
   - Aggregation: `group_by=<field>` (e.g. `publication_year`, `open_access.oa_status`, `authorships.institutions.country_code`, `primary_topic.id`) returns `group_by: [{key, key_display_name, count}]`.

5. **Citation Network & Related Works:**
   - Works expose `referenced_works` (outgoing citations), `related_works` (OpenAlex algorithmic similarity), and `cited_by_api_url` (incoming citations via `/works?filter=cites:W...`).
   - `counts_by_year` provides yearly citation trajectories on Works, Authors, Sources, Institutions, Publishers, and Funders.

---

## 3. Secondary Provider Ecosystem Findings

| Provider | Base URL | Role in LRI | Key Nuances |
|---|---|---|---|
| **Crossref** | `https://api.crossref.org` | DOI metadata, publisher/funder enrichment, reference counts | Polite pool via `mailto` header; `rows` pagination |
| **Europe PMC** | `https://www.ebi.ac.uk/europepmc/webservices/rest` | Biomedical abstracts, full-text OA XML flags (`isOpenAccess`, `inEPMC`), PMID/PMCID | `cursorMark` pagination, `resultType=core` for full abstract |
| **NCBI PubMed** | `https://eutils.ncbi.nlm.nih.gov/entrez/eutils` | `esearch.fcgi` + `esummary.fcgi` / `efetch.fcgi` for PubMed indexing | 3 req/sec without API key, 10 req/sec with `NCBI_API_KEY` |
| **ORCID** | `https://pub.orcid.org/v3.0` | Verified researcher profiles, employments, works | Public API requires `Accept: application/json` |
| **DataCite** | `https://api.datacite.org` | Datasets, software, preprints, DOIs outside Crossref | JSON:API format |
| **ROR v2** | `https://api.ror.org/v2/organizations` | Canonical institution registry, hierarchy, country, acronyms | Verified live; v2 schema with `names`, `locations`, `types` |
| **Unpaywall** | `https://api.unpaywall.org/v2/{doi}` | Legal OA location discovery (`best_oa_location`, `oa_locations`) | Requires `email` query parameter |

---

## 4. Product Differentiation: How LRI Surpasses OpenAlex

1. **Unified Multi-Provider Provenance:** Merges OpenAlex with Europe PMC, PubMed, Crossref, DataCite, ROR, ORCID, and Unpaywall while preserving original provider IDs, retrieval timestamps, and DOI deduplication.
2. **Explicit Search Scope Transparency:** Clearly distinguishes Metadata vs. Abstract vs. Full-Text Indexed (`has_fulltext`) vs. Legal OA Full-Text (`oa_url`).
3. **AI Research Intelligence:** Natural-language-to-OQL/filter query translation, structured abstract analysis, gap exploration, and citation-backed synthesis that strictly separates verified metadata from AI interpretation.
4. **Integrated Bibliometric Analytics:** One-click annual trends, citation distributions, country/institution/author rankings, keyword co-occurrence, collaboration networks, and VOSviewer-compatible CSV/network exports.
5. **Systematic Review Studio:** End-to-end PRISMA 2020 workflow (search strategy builder, multi-DB import, DOI/title deduplication, dual-stage screening, conflict resolution, study extraction, CSV/RIS export).
