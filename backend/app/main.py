import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from sqlalchemy import text

from backend.app.api.v1.routes import (
    agent,
    alerts,
    auth,
    automation,
    investment,
    localities,
    market,
    news_infra,
    notifications,
    property as property_route,
    simulation,
    surveillance,
    system,
    workspace,
)
from backend.app.automation.engine import automation_engine
from backend.app.core.config import get_settings, validate_runtime_security
from backend.app.core.logging import logger
from backend.app.core.rate_limit import limiter
from backend.app.db.base import Base
from backend.app.db.session import SessionLocal, engine

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    sec_warnings = validate_runtime_security(settings)
    for w in sec_warnings:
        logger.warning(w, extra={"extra_data": {"env": settings.APP_ENV}})

    # Production schema evolution must be executed explicitly via Alembic migrations (`alembic upgrade head`).
    # Automatic create_all is restricted strictly to local dev and isolated pytest runs.
    if settings.APP_ENV.strip().lower() in {"development", "test", "testing"}:
        Base.metadata.create_all(bind=engine)

    try:
        automation_engine.start(session_factory=SessionLocal)
        from backend.app.automation.events import event_processor
        from backend.app.automation.orchestrator import workflow_orchestrator

        with SessionLocal() as init_db:
            event_processor.ensure_default_rules(init_db)
            workflow_orchestrator.ensure_default_workflows(init_db)
    except Exception:
        logger.exception("Automation engine failed to initialize during startup (API remains available)")

    logger.info("PROPHECY AI API started", extra={"extra_data": {"env": settings.APP_ENV, "docs": settings.docs_enabled}})
    yield
    automation_engine.shutdown()
    logger.info("PROPHECY AI API shutting down")


app = FastAPI(
    title="PROPHECY AI — India Real Estate Intelligence API",
    description=(
        "Property Intelligence, Forecasting & Market Surveillance System for India. "
        "Separates asking prices, registered transactions, official indices, and synthetic demonstration records."
    ),
    version=settings.APP_VERSION,
    docs_url="/docs" if settings.docs_enabled else None,
    redoc_url="/redoc" if settings.docs_enabled else None,
    openapi_url="/openapi.json" if settings.docs_enabled else None,
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    req_id = str(uuid.uuid4())[:8]
    start = time.perf_counter()

    # Request payload size guard against oversized JSON/flood requests
    cl_header = request.headers.get("content-length")
    if cl_header is not None:
        try:
            if int(cl_header) > settings.MAX_REQUEST_BODY_BYTES:
                return JSONResponse(
                    status_code=413,
                    content={"detail": f"Request payload exceeds maximum limit ({settings.MAX_REQUEST_BODY_BYTES} bytes).", "request_id": req_id},
                )
        except ValueError:
            return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header.", "request_id": req_id})

    try:
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
        response.headers["X-Request-ID"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        if request.url.path.startswith(f"{settings.API_V1_PREFIX}/auth"):
            response.headers["Cache-Control"] = "no-store"
        logger.info(
            f"{request.method} {request.url.path} -> {response.status_code} ({duration_ms}ms)",
            extra={"request_id": req_id},
        )
        return response
    except Exception:
        logger.exception("Unhandled server exception", extra={"request_id": req_id})
        return JSONResponse(status_code=500, content={"detail": "Internal server error.", "request_id": req_id})


@app.get("/health", tags=["Health"])
def health_check():
    db_ok = False
    schema_revision = None
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
            db_ok = True
            try:
                rev_row = db.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).first()
                if rev_row:
                    schema_revision = str(rev_row[0])
            except Exception:
                schema_revision = None
    except Exception:
        db_ok = False
    return {
        "status": "healthy" if db_ok else "degraded",
        "database_connected": db_ok,
        "schema_revision": schema_revision,
        "app": settings.APP_NAME,
        "app_env": settings.APP_ENV,
        "version": settings.APP_VERSION,
        "demonstration_mode": settings.ALLOW_SYNTHETIC_DEMO_DATA,
    }


api_prefix = settings.API_V1_PREFIX
app.include_router(auth.router, prefix=api_prefix)
app.include_router(market.router, prefix=api_prefix)
app.include_router(property_route.router, prefix=api_prefix)
app.include_router(investment.router, prefix=api_prefix)
app.include_router(simulation.router, prefix=api_prefix)
app.include_router(workspace.router, prefix=api_prefix)
app.include_router(localities.router, prefix=api_prefix)
app.include_router(surveillance.router, prefix=api_prefix)
app.include_router(news_infra.router, prefix=api_prefix)
app.include_router(alerts.router, prefix=api_prefix)
app.include_router(notifications.router, prefix=api_prefix)
app.include_router(agent.router, prefix=api_prefix)
app.include_router(system.router, prefix=api_prefix)
app.include_router(automation.router, prefix=api_prefix)
