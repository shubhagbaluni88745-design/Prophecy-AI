"""
Phase H1.2 + H1.4 Verification Tests:
- Dedicated single-owner scheduler lifecycle & duplicate-owner prevention.
- Idempotent initialization of AutomationJob, AutomationEventRule, and AutomationWorkflow
  across fresh DBs, existing DBs, repeated startups, disabled scheduler mode, and dedicated mode.
- Preservation of user-defined and user-modified rules/workflows across restarts.
"""

import threading
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.automation.engine import AutomationEngine
from backend.app.automation.scheduler import run_dedicated_scheduler
from backend.app.core.config import get_settings
from backend.app.db.base import Base
from backend.app.db.models import (
    AutomationEventRule,
    AutomationJob,
    AutomationWorkflow,
)


def _sqlite_session_factory(db_path: Path):
    eng = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False}, future=True)
    Base.metadata.create_all(bind=eng)
    return eng, sessionmaker(autocommit=False, autoflush=False, bind=eng, future=True)


def test_h1_idempotent_a2_initialization_fresh_repeated_disabled_and_user_preserved(tmp_path):
    db_file = tmp_path / "h1_init_test.db"
    eng, Sf = _sqlite_session_factory(db_file)
    try:
        # 1. Fresh DB startup with scheduler disabled still seeds all Phase A1/A2 defaults safely
        engine1 = AutomationEngine()
        engine1.start(session_factory=Sf, force_enable_scheduler=False, scheduler_role="disabled")
        assert engine1.get_scheduler_status()["scheduler_state"] == "disabled"
        engine1.shutdown(wait_seconds=0.1)

        with Sf() as db:
            jobs_c1 = db.query(AutomationJob).count()
            rules_c1 = db.query(AutomationEventRule).count()
            wf_c1 = db.query(AutomationWorkflow).count()
            assert jobs_c1 == 5
            assert rules_c1 == 11
            assert wf_c1 == 2

            # 2. Simulate user customizing a default rule and adding a custom rule + workflow
            first_rule = db.query(AutomationEventRule).order_by(AutomationEventRule.id.asc()).first()
            first_rule_id = first_rule.id
            first_rule.is_enabled = False
            first_rule.cooldown_minutes = 777

            custom_rule = AutomationEventRule(
                rule_key="user_custom_rule_h1",
                name="User Custom Rule",
                event_type="MARKET_ANOMALY_DETECTED",
                severity="critical",
                is_enabled=False,
                cooldown_minutes=45,
                dedup_window_minutes=90,
                action_type="notify",
                notification_category="market_surveillance_anomaly",
                threshold_note="User preserved config",
            )
            db.add(custom_rule)
            first_wf = db.query(AutomationWorkflow).order_by(AutomationWorkflow.id.asc()).first()
            first_wf_id = first_wf.id
            first_wf.is_enabled = False
            db.commit()

        # 3. Repeated startup in dedicated-delegated API mode must create 0 duplicates and preserve user changes
        engine2 = AutomationEngine()
        engine2.start(session_factory=Sf, force_enable_scheduler=True, scheduler_role="dedicated")
        # Shut down via clean lifecycle; wait: verify dedicated-api mode doesn't spawn scheduler
        engine2.shutdown(wait_seconds=0.1)

        engine_api = AutomationEngine()
        engine_api.start(session_factory=Sf, force_enable_scheduler=True, scheduler_role="dedicated", acquire_owner_lock=False)
        engine_api.shutdown(wait_seconds=0.1)

        with Sf() as db:
            assert db.query(AutomationJob).count() == 5
            assert db.query(AutomationEventRule).count() == 12  # 11 defaults + 1 user custom rule
            assert db.query(AutomationWorkflow).count() == 2

            reloaded_rule = db.query(AutomationEventRule).filter(AutomationEventRule.id == first_rule_id).first()
            assert reloaded_rule.is_enabled is False
            assert reloaded_rule.cooldown_minutes == 777

            reloaded_custom = db.query(AutomationEventRule).filter(AutomationEventRule.rule_key == "user_custom_rule_h1").first()
            assert reloaded_custom is not None and reloaded_custom.is_enabled is False

            reloaded_wf = db.query(AutomationWorkflow).filter(AutomationWorkflow.id == first_wf_id).first()
            assert reloaded_wf.is_enabled is False
    finally:
        eng.dispose()


def test_h1_dedicated_scheduler_entrypoint_ownership_and_graceful_shutdown(monkeypatch, tmp_path):
    db_file = tmp_path / "h1_sched.db"
    lock_dir = tmp_path / "sched_locks"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("AUTOMATION_SCHEDULER_LOCK_DIR", str(lock_dir))
    monkeypatch.setenv("ENABLE_SCHEDULER", "true")
    monkeypatch.setenv("AUTOMATION_SCHEDULER_MODE", "dedicated")
    get_settings.cache_clear()

    eng = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False}, future=True)
    Base.metadata.create_all(bind=eng)
    Sf = sessionmaker(autocommit=False, autoflush=False, bind=eng, future=True)
    monkeypatch.setattr("backend.app.automation.scheduler.SessionLocal", Sf)

    stop_primary = threading.Event()
    results = {}

    def _run_primary():
        results["primary_rc"] = run_dedicated_scheduler(stop_event=stop_primary, poll_seconds=0.05)

    try:
        # API worker mode must NOT become a duplicate scheduler owner when AUTOMATION_SCHEDULER_MODE=dedicated
        api_eng = AutomationEngine()
        api_eng.start(session_factory=Sf)
        api_snap = api_eng.get_scheduler_status()
        assert api_snap["running"] is False
        assert api_snap["scheduler_state"] == "delegated_to_dedicated_worker"
        api_eng.shutdown(wait_seconds=0.1)

        # Start dedicated scheduler on thread, verify ownership conflict blocks duplicate dedicated instance cleanly
        t = threading.Thread(target=_run_primary, daemon=True)
        t.start()

        # Wait briefly until lock metadata appears on disk
        import time

        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline and not list(lock_dir.glob("*.owner.json")):
            time.sleep(0.05)
        assert list(lock_dir.glob("*.owner.json")), "Primary dedicated scheduler never acquired ownership lock"

        # Second dedicated scheduler must refuse startup and exit non-zero (code 2)
        dup_rc = run_dedicated_scheduler(stop_event=threading.Event(), poll_seconds=0.05)
        assert dup_rc == 2

        stop_primary.set()
        t.join(timeout=3.0)
        assert results.get("primary_rc") == 0

        # Ensure DB defaults initialized by dedicated scheduler alone
        with Sf() as db:
            assert db.query(AutomationJob).count() == 5
            assert db.query(AutomationEventRule).count() == 11
            assert db.query(AutomationWorkflow).count() == 2
    finally:
        stop_primary.set()
        eng.dispose()
        get_settings.cache_clear()
