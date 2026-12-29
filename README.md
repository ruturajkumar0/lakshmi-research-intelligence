# Lakshmi Research Intelligence (LRI)

**By Lakshmi Biosciences** — Global Scholarly Discovery, Hybrid Search, Bibliometric Analytics & Systematic Review Platform.

## Local Quickstart

```bash
./start.sh
# Frontend: http://127.0.0.1:5173
# Backend:  http://127.0.0.1:8000/docs
```

## Free Hosting Setup
1. **Frontend (GitHub Pages — Free):** Automatically builds and deploys `frontend/` via `.github/workflows/deploy-pages.yml`. Set repository variable `VITE_API_BASE` to your live backend URL once deployed.
2. **Backend (Render.com — Free Tier):** Connect this GitHub repo in Render using `render.yaml` (`lri-backend` Python FastAPI service).
