# Known Limitations & Dependencies

1. **OpenAlex Daily Budget:** Without `OPENALEX_API_KEY`, OpenAlex enforces a shared `$0.10/day` per-IP budget (`$1.00/day` with a free key). LRI mitigates this with persistent SQLite caching (`provider_cache`), but high-volume production use should configure `OPENALEX_API_KEY` in `.env`.
2. **Optional LLM Synthesis:** When `OPENAI_API_KEY` is not set, AI Assistant uses deterministic evidence-grounded synthesis over retrieved OpenAlex abstracts and metadata. Setting `OPENAI_API_KEY` upgrades narrative synthesis while preserving strict citation grounding.
3. **Local Database & Search Defaults:** Local standalone mode uses SQLite (`lri/data/lri.db`) and live OpenAlex/provider federation because PostgreSQL/Redis/Docker daemons are not running in the local environment. Production deployment via `lri/docker-compose.yml` uses PostgreSQL 16 and Redis 7.
4. **Full-Text Availability:** OpenAlex `has_fulltext: true` covers only works where OpenAlex successfully parsed open-access body text. LRI never fabricates full text or redistributes copyrighted PDFs.
5. **PRISMA & Bibliometric Caveats:** PRISMA 2020 flow counts reflect user screening decisions only; human reviewer judgment is required. Citation counts lag behind publication dates and vary by discipline.
