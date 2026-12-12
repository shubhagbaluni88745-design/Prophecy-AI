"""
Phase H1 PostgreSQL & PostGIS Real Database Integration Verification.

Executes strictly when `TEST_POSTGRES_URL` points to an accessible PostgreSQL/PostGIS server
(such as the CI `postgis/postgis:16-3.4` service or local staging Postgres).
Skips transparently when PostgreSQL is unavailable so local SQLite test suites never fabricate passes.
"""

from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess
import sys

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from backend.app.api.v1.routes.localities import _haversine_km
from backend.app.automation.engine import SchedulerOwnershipLock
from backend.app.automation.events import event_processor
from backend.app.automation.orchestrator import workflow_orchestrator
from backend.app.db.base import Base
from backend.app.db.models import AutomationEvent, City, Locality, State


def _get_pg_url() -> str:
    return (os.environ.get("TEST_POSTGRES_URL") or "").strip()


@pytest.fixture(scope="module")
def pg_engine_and_session():
    pg_url = _get_pg_url()
    if not pg_url or not pg_url.startswith("postgresql"):
        pytest.skip("TEST_POSTGRES_URL not configured; skipping live PostgreSQL/PostGIS verification.")

    engine = create_engine(pg_url, pool_pre_ping=True, future=True)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:
        engine.dispose()
        pytest.skip(f"PostgreSQL server unreachable for TEST_POSTGRES_URL: {exc}")

    # Ensure fresh Alembic upgrade on disposable CI/test PostgreSQL DB
    env = os.environ.copy()
    env["DATABASE_URL"] = pg_url
    root = str(Path(__file__).resolve().parents[2])
    up = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
    )
    assert up.returncode == 0, f"alembic upgrade head failed on PostgreSQL: {up.stderr}\n{up.stdout}"

    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    yield engine, Session
    engine.dispose()


def test_postgres_schema_constraints_rollback_and_timezones(pg_engine_and_session):
    engine, SessionPG = pg_engine_and_session
    insp = inspect(engine)
    db_tables = set(insp.get_table_names())
    missing = set(Base.metadata.tables.keys()) - db_tables
    assert not missing, f"Missing SQLAlchemy tables on PostgreSQL: {missing}"

    with SessionPG() as db:
        st = State(name="PG Test State H1", code="PG1", region="North", is_union_territory=False)
        db.add(st)
        db.flush()
        city = City(
            state_id=st.id,
            name="PG Test City H1",
            tier="Tier-2",
            region="North",
            latitude=28.6139,
            longitude=77.2090,
        )
        db.add(city)
        db.flush()
        loc = Locality(
            city_id=city.id,
            name="PG Test Locality H1",
            latitude=28.6279,
            longitude=77.3649,
        )
        db.add(loc)
        db.commit()

        # Verify timezone-aware UTC timestamp persistence & rollback on unique violation
        ev1, created1 = event_processor.enqueue_event(
            db,
            event_type="SYSTEM_HEALTH_DEGRADED",
            event_source="pg_h1_test",
            idempotency_key="pg-h1-unique-key-1",
            payload={"test": True},
        )
        assert created1 is True
        assert ev1.created_at.tzinfo is not None

        db.add(
            AutomationEvent(
                event_uid="pg-dup-uid-test",
                event_type="SYSTEM_HEALTH_DEGRADED",
                event_source="pg_h1_test",
                correlation_id="pg-dup-corr",
                idempotency_key="pg-h1-unique-key-1",
                created_at=datetime.now(timezone.utc),
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # Test cascade cleanup via rollback/delete
        db.delete(ev1)
        db.delete(st)
        db.commit()


def test_postgres_postgis_extension_and_spatial_distance(pg_engine_and_session):
    engine, _ = pg_engine_and_session
    with engine.connect() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        conn.commit()
        ver = conn.execute(text("SELECT PostGIS_Version()")).scalar()
        assert ver, "PostGIS_Version() returned empty"

        # Verify ST_Distance geography matches application Haversine for Sector 62 vs Sector 18 (Noida)
        pg_meters = conn.execute(
            text(
                "SELECT ST_Distance("
                "ST_SetSRID(ST_MakePoint(77.3649, 28.6279), 4326)::geography, "
                "ST_SetSRID(ST_MakePoint(77.3261, 28.5708), 4326)::geography)"
            )
        ).scalar()
    py_km = _haversine_km(28.6279, 77.3649, 28.5708, 77.3261)
    assert abs((pg_meters / 1000.0) - py_km) < 0.15


def test_postgres_advisory_lock_multi_container_exclusion(pg_engine_and_session, tmp_path):
    engine, SessionPG = pg_engine_and_session
    pg_url = str(engine.url)

    # Separate lock_dir simulates two isolated containers without shared OS /tmp files
    lock_a = SchedulerOwnershipLock(pg_url, lock_dir=str(tmp_path / "container_a"))
    lock_b = SchedulerOwnershipLock(pg_url, lock_dir=str(tmp_path / "container_b"))

    try:
        acq_a, meta_a = lock_a.acquire(mode="dedicated", session_factory=SessionPG)
        assert acq_a is True, f"Container A failed to acquire PostgreSQL advisory lock: {meta_a}"

        acq_b, _ = lock_b.acquire(mode="dedicated", session_factory=SessionPG)
        assert acq_b is False, "Container B MUST be blocked by PostgreSQL pg_try_advisory_lock"

        lock_a.release()
        acq_b2, _ = lock_b.acquire(mode="dedicated", session_factory=SessionPG)
        assert acq_b2 is True, "Container B should acquire PostgreSQL advisory lock after A releases"
    finally:
        lock_a.release()
        lock_b.release()


def test_postgres_default_automation_rules_and_workflows_idempotent(pg_engine_and_session):
    _, SessionPG = pg_engine_and_session
    with SessionPG() as db:
        event_processor.ensure_default_rules(db)
        workflow_orchestrator.ensure_default_workflows(db)
        c1 = event_processor.ensure_default_rules(db)
        c2 = workflow_orchestrator.ensure_default_workflows(db)
        assert c1 == 0
        assert c2 == 0
