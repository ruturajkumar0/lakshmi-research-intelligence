"""Application configuration for Lakshmi Research Intelligence."""
from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent.parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "lri.db"


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Lakshmi Research Intelligence"
    app_version: str = "1.0.0"
    environment: str = "development"
    debug: bool = False

    # Database & Cache
    database_url: str = f"sqlite:///{DEFAULT_DB_PATH}"
    redis_url: str | None = None
    cache_ttl_seconds: int = 3600

    # Security
    jwt_secret: str = "lri-dev-secret-change-in-production-lakshmi-2026"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24
    rate_limit_per_minute: int = 120
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8088,http://127.0.0.1:8088"

    # External Scholarly Provider Credentials (optional; never hardcoded)
    openalex_api_key: str | None = None
    openalex_email: str = "research@lakshmibiosciences.com"
    ncbi_api_key: str | None = None
    unpaywall_email: str = "research@lakshmibiosciences.com"
    crossref_mailto: str = "research@lakshmibiosciences.com"

    # Optional AI LLM Key (falls back to deterministic evidence-grounded synthesis if unset)
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"


@lru_cache
def get_settings() -> Settings:
    return Settings()
