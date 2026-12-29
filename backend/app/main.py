"""FastAPI application entrypoint for Lakshmi Research Intelligence (LRI)."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import get_settings
from .database import SessionLocal, init_db
from .models import User
from .routers import ai, analytics, auth, discovery, reviews
from .security import SlidingWindowRateLimiter, hash_password

settings = get_settings()

logging.basicConfig(
    level=logging.INFO,
    format='{"time":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":"%(message)s"}',
)
logger = logging.getLogger("lri.api")

rate_limiter = SlidingWindowRateLimiter(max_requests=settings.rate_limit_per_minute, window_seconds=60)


def _seed_default_users() -> None:
    db = SessionLocal()
    try:
        defaults = [
            ("researcher@lakshmibiosciences.com", "Dr. Aarav Sharma", "researcher"),
            ("lead@lakshmibiosciences.com", "Dr. Meera Krishnan", "lead_reviewer"),
            ("admin@lakshmibiosciences.com", "LRI Platform Admin", "admin"),
        ]
        for email, name, role in defaults:
            if not db.query(User).filter(User.email == email).first():
                db.add(
                    User(
                        email=email,
                        full_name=name,
                        organization="Lakshmi Biosciences",
                        role=role,
                        password_hash=hash_password("lri2026!"),
                    )
                )
        db.commit()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    _seed_default_users()
    logger.info("Lakshmi Research Intelligence API initialized")
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Global Scholarly Research Discovery, Bibliometric Analytics & Systematic Review Platform by Lakshmi Biosciences.",
    lifespan=lifespan,
)

origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_and_rate_limit_middleware(request: Request, call_next):
    rate_limiter.check(request)
    try:
        response = await call_next(request)
    except Exception as exc:
        logger.exception("Unhandled error: %s", exc)
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.get("/api/v1/health")
def health():
    return {
        "status": "healthy",
        "service": settings.app_name,
        "version": settings.app_version,
        "llm_configured": bool(settings.openai_api_key),
        "openalex_key_configured": bool(settings.openalex_api_key),
    }


app.include_router(auth.router)
app.include_router(discovery.router)
app.include_router(analytics.router)
app.include_router(ai.router)
app.include_router(reviews.router)
