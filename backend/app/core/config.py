from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "PROPHECY AI"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "development"
    LOG_LEVEL: str = "INFO"
    API_V1_PREFIX: str = "/api/v1"
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173"

    # Security
    SECRET_KEY: str = Field(
        default="dev-only-insecure-secret-key-change-in-production-32bytes"
    )
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    RATE_LIMIT_DEFAULT: str = "120/minute"
    RATE_LIMIT_AGENT: str = "25/minute"

    # Database
    DATABASE_URL: str = f"sqlite:///{(BASE_DIR / 'prophecy_dev.db').as_posix()}"

    # MLflow & Artifacts
    MLFLOW_TRACKING_URI: str = f"sqlite:///{(BASE_DIR / 'mlflow.db').as_posix()}"
    MLFLOW_EXPERIMENT_NAME: str = "prophecy-ai-india-realestate"
    MODEL_ARTIFACTS_DIR: str = str(BASE_DIR / "models" / "artifacts")
    DATA_RAW_DIR: str = str(BASE_DIR / "data" / "raw")
    DATA_PROCESSED_DIR: str = str(BASE_DIR / "data" / "processed")

    # AI Agent / LLM
    LLM_PROVIDER: str = "none"
    LLM_API_KEY: str = ""
    LLM_MODEL: str = "gemini-2.5-flash"

    # External Connectors
    DATA_GOV_IN_API_KEY: str = ""
    LICENSED_LISTINGS_API_URL: str = ""
    LICENSED_LISTINGS_API_KEY: str = ""
    NEWS_RSS_FEEDS: str = (
        "https://economictimes.indiatimes.com/wealth/real-estate/rssfeeds/49983862.cms,"
        "https://www.livemint.com/rss/companies"
    )

    # Worker / Automation
    ENABLE_SCHEDULER: bool = True
    INGESTION_INTERVAL_MINUTES: int = 360
    ANOMALY_SCAN_INTERVAL_MINUTES: int = 120
    FRESHNESS_CHECK_INTERVAL_MINUTES: int = 60

    # Demonstration Data Policy
    ALLOW_SYNTHETIC_DEMO_DATA: bool = True

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def news_rss_feeds_list(self) -> List[str]:
        return [u.strip() for u in self.NEWS_RSS_FEEDS.split(",") if u.strip()]

    @property
    def is_postgres(self) -> bool:
        return self.DATABASE_URL.startswith("postgresql")


@lru_cache
def get_settings() -> Settings:
    return Settings()
