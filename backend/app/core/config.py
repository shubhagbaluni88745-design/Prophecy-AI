from functools import lru_cache
from pathlib import Path
from typing import List, Optional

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
    ENABLE_API_DOCS: Optional[bool] = None
    MAX_REQUEST_BODY_BYTES: int = 2_097_152  # 2 MiB max payload limit
    AUTO_SEED_DEMO: bool = False
    BACKUP_RETENTION_DAYS: int = 14

    # Security
    SECRET_KEY: str = Field(
        default="dev-only-insecure-secret-key-change-in-production-32bytes"
    )
    PREVIEW_TOKEN_SIGNING_KEY: str = Field(default="")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    RATE_LIMIT_DEFAULT: str = "120/minute"
    RATE_LIMIT_AGENT: str = "25/minute"
    RATE_LIMIT_AUTH: str = "20/minute"

    # Database
    DATABASE_URL: str = f"sqlite:///{(BASE_DIR / 'prophecy_dev.db').as_posix()}"
    DB_POOL_SIZE: int = 3
    DB_MAX_OVERFLOW: int = 5
    DB_POOL_RECYCLE_SECONDS: int = 1800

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
    MOSPI_API_TOKEN: str = ""
    LICENSED_LISTINGS_API_URL: str = ""
    LICENSED_LISTINGS_API_KEY: str = ""
    REQUEST_TIMEOUT_SECONDS: int = 10
    NEWS_RSS_FEEDS: str = (
        "https://economictimes.indiatimes.com/wealth/real-estate/rssfeeds/49983862.cms,"
        "https://www.livemint.com/rss/companies"
    )

    # Worker / Automation
    ENABLE_SCHEDULER: bool = True
    AUTOMATION_SCHEDULER_MODE: str = "in_process"  # "in_process" | "dedicated" | "disabled"
    AUTOMATION_SCHEDULER_LOCK_DIR: Optional[str] = None
    AUTOMATION_HISTORY_RETENTION_DAYS: int = 30
    AUTOMATION_HISTORY_MAX_ROWS_PER_JOB: int = 500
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

    @property
    def is_production_like(self) -> bool:
        return self.APP_ENV.strip().lower() in {"production", "staging"}

    @property
    def docs_enabled(self) -> bool:
        if self.ENABLE_API_DOCS is not None:
            return self.ENABLE_API_DOCS
        return not self.is_production_like


def validate_runtime_security(settings: Settings) -> List[str]:
    """
    Validates mandatory configuration secrets and CORS posture.
    Raises RuntimeError when APP_ENV is production/staging with unsafe defaults.
    Returns non-fatal operational warnings for logs.
    """
    warnings: List[str] = []
    secret = (settings.SECRET_KEY or "").strip()
    weak_markers = ("dev-only-insecure", "CHANGE_ME", "secret", "changeme")
    is_weak_secret = len(secret) < 32 or any(m.lower() in secret.lower() for m in weak_markers)
    has_wildcard_cors = "*" in settings.cors_origins_list

    if settings.is_production_like:
        if is_weak_secret:
            raise RuntimeError(
                "Refusing startup in production/staging with weak or placeholder SECRET_KEY. "
                "Generate a >=32-byte cryptographic key before starting."
            )
        p_key = (settings.PREVIEW_TOKEN_SIGNING_KEY or "").strip()
        if p_key and (len(p_key) < 32 or any(m.lower() in p_key.lower() for m in weak_markers)):
            raise RuntimeError(
                "Refusing startup in production/staging with weak or placeholder PREVIEW_TOKEN_SIGNING_KEY."
            )
        if has_wildcard_cors or not settings.cors_origins_list:
            raise RuntimeError(
                "Refusing startup in production/staging with wildcard '*' or empty CORS_ORIGINS."
            )
        if settings.ALLOW_SYNTHETIC_DEMO_DATA:
            warnings.append("ALLOW_SYNTHETIC_DEMO_DATA is true in production/staging; demo datasets remain labeled.")
        multi_worker_env = any(
            (os_val := __import__("os").environ.get(v)) and os_val.strip().isdigit() and int(os_val.strip()) > 1
            for v in ("WEB_CONCURRENCY", "UVICORN_WORKERS")
        )
        if settings.ENABLE_SCHEDULER and settings.AUTOMATION_SCHEDULER_MODE.strip().lower() == "in_process" and multi_worker_env:
            warnings.append(
                "AUTOMATION_SCHEDULER_MODE=in_process with multiple workers risks duplicate APScheduler execution; "
                "use AUTOMATION_SCHEDULER_MODE=dedicated with `python -m backend.app.automation.scheduler`."
            )
    else:
        if is_weak_secret:
            warnings.append("Using development SECRET_KEY; replace before deploying to staging or production.")
    return warnings


@lru_cache
def get_settings() -> Settings:
    return Settings()


def resolve_artifact_path(raw_path: Optional[str]) -> Optional[Path]:
    """Resolves a ModelRegistry artifact path locally, falling back to MODEL_ARTIFACTS_DIR by basename."""
    if not raw_path:
        return None
    direct = Path(raw_path)
    if direct.exists():
        return direct
    basename = Path(str(raw_path).replace("\\", "/")).name
    if not basename:
        return direct
    fallback = Path(get_settings().MODEL_ARTIFACTS_DIR) / basename
    return fallback if fallback.exists() else direct
