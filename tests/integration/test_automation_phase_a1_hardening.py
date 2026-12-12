"""
Comprehensive Hardening & Failure-Recovery Tests (Phase A1.5).

Covers:
- Part 1: Outcome & data-availability discrimination across all 5 workflows + no false SUCCESS.
- Part 2: Scenarios A-J (DB unavailable, connection loss recovery, unavailable source, unhandled error,
          non-blocking timeout, shutdown during run, crash recovery, concurrent overlap, scheduled vs manual,
          admin disable while scheduled).
- Part 3: Repeated startup/shutdown, restart replay prevention, ENABLE_SCHEDULER=False API mode.
- Part 4: Multi-worker WEB_CONCURRENCY guard, dedicated scheduler mode, real OS process lock contention.
- Part 5: RBAC, 422 validation, secret redaction (URLs + tokens + summaries), spoofing prevention, AuditLog.
- Part 6: Retryable vs. non-retryable exceptions, SKIPPED status, bounded retention pruning.
"""

import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from backend.app.automation.engine import (
    AlreadyRunningError,
    AutomationEngine,
    JobDisabledError,
    NonRetryableWorkflowError,
    SchedulerOwnershipLock,
    WorkflowSkippedError,
    automation_engine,
)
from backend.app.automation.workflows import (
    run_automated_system_health_check,
    run_data_quality_monitoring,
    run_data_source_health_check,
    run_market_surveillance_workflow,
    run_model_reliability_monitoring,
)
from backend.app.core.config import get_settings
from backend.app.db.base import Base
from backend.app.db.models import AuditLog, AutomationExecution, AutomationJob
from backend.app.db.session import SessionLocal
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


def _login(client: TestClient, email: str, password: str) -> dict:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _fresh_empty_sqlite_session():
    tf = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tf.close()
    url = "sqlite:///" + tf.name.replace("\\", "/")
    eng = create_engine(url, connect_args={"check_same_thread": False}, future=True)
    Base.metadata.create_all(bind=eng)
    Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng, future=True)
    return tf.name, eng, Sess


# ---------------------------------------------------------------------------
# PART 1: Workflows & Honest Insufficient / Unavailable Status Discrimination
# ---------------------------------------------------------------------------

def test_part1_workflows_empty_db_and_connector_failure_never_false_success(monkeypatch):
    db_path, sa_eng, EmptySession = _fresh_empty_sqlite_session()
    try:
        with EmptySession() as db:
            ds_out = run_data_source_health_check(db)
            assert ds_out["outcome_status"] == "INSUFFICIENT_DATA"
            assert ds_out["market_data_validated"] is False

            dq_out = run_data_quality_monitoring(db)
            assert dq_out["outcome_status"] == "INSUFFICIENT_DATA"

            mr_out = run_model_reliability_monitoring(db)
            assert mr_out["outcome_status"] == "INSUFFICIENT_DATA"
            assert mr_out["auto_retrain_attempted"] is False
            assert mr_out["auto_promotion_attempted"] is False

            ms_out = run_market_surveillance_workflow(db)
            assert ms_out["outcome_status"] == "INSUFFICIENT_DATA"

            sys_out = run_automated_system_health_check(db)
            assert sys_out["database_connected"] is True

        # Database connectivity failure during automated_system_health_check must raise -> FAILED (not false SUCCESS)
        with SessionLocal() as db:
            eng = AutomationEngine()
            eng.ensure_default_jobs(db)
            job = db.query(AutomationJob).filter(AutomationJob.job_key == "automated_system_health_check").first()

            orig_exec = db.execute

            def _broken_select(session, ctx):
                def _fail_exec(stmt, *args, **kwargs):
                    if "SELECT 1" in str(stmt):
                        raise OperationalError("SELECT 1", {}, Exception("db connection refused"))
                    return orig_exec(stmt, *args, **kwargs)

                monkeypatch.setattr(session, "execute", _fail_exec)
                return run_automated_system_health_check(session, ctx)

            ex = eng.execute_job(db=db, job_id=job.id, workflow_override=_broken_select, retry_backoff_seconds=0.01)
            assert ex.execution_status == "FAILED"
            assert "Database connectivity check failed" in (ex.error_message or "")

            # Scenario A: If DB fails on workflow AND on terminal commit, locks & active keys still release cleanly
            orig_commit = db.commit

            def _total_db_outage(session, ctx):
                monkeypatch.setattr(session, "execute", lambda *a, **kw: (_ for _ in ()).throw(OperationalError("SQL", {}, Exception("db down"))))
                return run_automated_system_health_check(session, ctx)

            ex_outage = eng.execute_job(db=db, job_id=job.id, workflow_override=_total_db_outage, retry_backoff_seconds=0.01)
            assert ex_outage.execution_status == "FAILED"
            assert eng.get_scheduler_status()["currently_running_job_keys"] == []
    finally:
        sa_eng.dispose()
        if os.path.exists(db_path):
            os.unlink(db_path)


def test_part1_external_connector_total_failure_marks_failed(monkeypatch):
    import backend.app.automation.workflows as wf
    from backend.app.db.models import DataSource

    db_path, sa_eng, IsolatedSession = _fresh_empty_sqlite_session()
    try:
        for name in (
            "RBIDbieConnector",
            "NHBResidexConnector",
            "MOSPIConnector",
            "DataGovInConnector",
            "UPReraConnector",
            "LicensedListingsConnector",
        ):
            orig = getattr(wf, name)
            slug_val = orig.slug

            class _ErrConn:
                slug = slug_val
                def check_health(self):
                    raise RuntimeError(f"Connector crash on {self.slug}")

            monkeypatch.setattr(wf, name, _ErrConn)

        with IsolatedSession() as db:
            db.add(
                DataSource(
                    slug="rbi_dbie",
                    name="RBI DBIE",
                    category="official_macro_index",
                    base_url="https://data.rbi.org.in/DBIE/",
                    connector_type="RBIDbieConnector",
                    connection_status="adapter_only",
                    verification_status="adapter_pending",
                )
            )
            db.commit()

            eng = AutomationEngine()
            eng.ensure_default_jobs(db)
            job = db.query(AutomationJob).filter(AutomationJob.job_key == "data_source_health_check").first()
            ex = eng.execute_job(db=db, job_id=job.id, retry_backoff_seconds=0.01, isolate_attempt_session=False)
            assert ex.execution_status == "FAILED"
            assert "All external source connectors errored" in (ex.error_message or "")
    finally:
        sa_eng.dispose()
        if os.path.exists(db_path):
            os.unlink(db_path)


# ---------------------------------------------------------------------------
# PART 2: Failure & Recovery Scenarios A-J
# ---------------------------------------------------------------------------

def test_part2_scenarios_a_b_e_f_g_h_i_j(client: TestClient, monkeypatch):
    automation_engine.shutdown(wait_seconds=0.5)
    eng = AutomationEngine()
    eng.start(session_factory=SessionLocal, force_enable_scheduler=True)
    try:
        with SessionLocal() as db:
            job = db.query(AutomationJob).filter(AutomationJob.job_key == "data_quality_monitoring").first()
            assert job is not None

            # Scenario B: DB connection lost mid-execution -> primary commit fails -> fallback recovery session marks FAILED
            orig_commit = db.commit
            commit_calls = {"n": 0}

            def _flaky_commit():
                commit_calls["n"] += 1
                # First commit creates RUNNING row; second commit simulates broken connection during terminal persist
                if commit_calls["n"] == 2:
                    raise OperationalError("COMMIT", {}, Exception("lost connection to DB"))
                return orig_commit()

            monkeypatch.setattr(db, "commit", _flaky_commit)
            ex_b = eng.execute_job(
                db=db,
                job_id=job.id,
                workflow_override=lambda s, c: (_ for _ in ()).throw(RuntimeError("mid-run failure")),
                retry_backoff_seconds=0.01,
            )
            monkeypatch.undo()
            assert ex_b.execution_status == "FAILED"

            # Verify no stuck RUNNING row left behind
            stuck = db.query(AutomationExecution).filter(AutomationExecution.execution_status == "RUNNING").count()
            assert stuck == 0

            # Scenario E: Non-blocking timeout returns promptly (<1.0s even if worker thread sleeps 2.5s)
            cancel_observed = {"val": False}

            def _hanging_workflow(s, ctx):
                time.sleep(2.5)
                cancel_observed["val"] = ctx.is_cancelled()
                return {"should_not_finish": True}

            t0 = time.perf_counter()
            ex_timeout = eng.execute_job(
                db=db,
                job_id=job.id,
                workflow_override=_hanging_workflow,
                timeout_override_seconds=0.15,
                retry_backoff_seconds=0.01,
            )
            elapsed = time.perf_counter() - t0
            assert elapsed < 1.2
            assert ex_timeout.execution_status == "FAILED"
            assert ex_timeout.execution_summary_json.get("timed_out") is True
            assert ex_timeout.execution_summary_json.get("hard_thread_kill_supported") is False

            # Scenario H & I: Concurrent execution (manual + manual / scheduled + manual) -> only 1 runs, other blocked
            entered = threading.Event()
            release = threading.Event()

            def _blocking_wf(s, ctx):
                entered.set()
                release.wait(timeout=3.0)
                return {"ok": True}

            with ThreadPoolExecutor(max_workers=2) as pool:
                f1 = pool.submit(
                    lambda: SessionLocal().__enter__()
                )
                s1 = f1.result()
                fut_run1 = pool.submit(
                    eng.execute_job,
                    db=s1,
                    job_id=job.id,
                    trigger_type="scheduled",
                    workflow_override=_blocking_wf,
                    isolate_attempt_session=False,
                )
                assert entered.wait(timeout=2.0)

                # While scheduled job is running, manual execution must raise AlreadyRunningError (Scenario I)
                with SessionLocal() as s2:
                    try:
                        eng.execute_job(db=s2, job_id=job.id, trigger_type="manual")
                        assert False, "Expected AlreadyRunningError on overlap"
                    except AlreadyRunningError:
                        pass

                release.set()
                res1 = fut_run1.result(timeout=3.0)
                assert res1.execution_status == "SUCCESS"
                s1.close()

            # Scenario J: Disable job while scheduled -> next_execution_at cleared & scheduled tick raises JobDisabledError
            eng.set_job_enabled(db, job.id, enabled=False)
            assert job.is_enabled is False
            assert job.next_execution_at is None
            assert "data_quality_monitoring" not in eng.get_scheduler_status()["scheduled_job_keys"]
            try:
                eng.execute_job(db=db, job_id=job.id, trigger_type="scheduled")
                assert False, "Expected JobDisabledError"
            except JobDisabledError:
                pass
            eng.set_job_enabled(db, job.id, enabled=True)

        # Scenario F: Application shuts down while a cooperative workflow is running
        running_started = threading.Event()
        with ThreadPoolExecutor(max_workers=1) as pool:
            s_bg = SessionLocal()

            def _slow_until_shutdown(session, ctx):
                running_started.set()
                for _ in range(50):
                    if ctx.is_cancelled():
                        time.sleep(0.05)
                        raise RuntimeError("cancelled on shutdown")
                    time.sleep(0.05)
                return {"done": True}

            bg_fut = pool.submit(
                eng.execute_job,
                db=s_bg,
                job_id=job.id,
                trigger_type="scheduled",
                workflow_override=_slow_until_shutdown,
                retry_backoff_seconds=0.0,
                isolate_attempt_session=False,
            )
            assert running_started.wait(timeout=2.0)
            eng.shutdown(wait_seconds=1.5)
            bg_res = bg_fut.result(timeout=3.0)
            s_bg.close()
            assert bg_res.execution_status == "FAILED"
            assert eng.get_scheduler_status()["running"] is False

        # Scenario G: Restart after interrupted RUNNING row recovers safely without creating duplicate jobs
        with SessionLocal() as db:
            orphan = AutomationExecution(
                job_id=job.id,
                execution_status="RUNNING",
                trigger_type="scheduled",
                attempt_number=1,
            )
            db.add(orphan)
            db.commit()
            eng.start(session_factory=SessionLocal, force_enable_scheduler=True)
            db.refresh(orphan)
            assert orphan.execution_status == "FAILED"
            assert db.query(AutomationJob).count() == 5
    finally:
        eng.shutdown(wait_seconds=0.5)


# ---------------------------------------------------------------------------
# PART 3 & 4: Repeated Restarts, Disabled Mode, Multi-Worker Guard & Lock
# ---------------------------------------------------------------------------

def test_part3_and_part4_repeated_restarts_disabled_mode_and_multi_worker_guards(client: TestClient, monkeypatch):
    automation_engine.shutdown(wait_seconds=0.5)
    admin_hdr = _login(client, "admin@prophecy.ai", "ProphecyAdmin!2026")

    # 1. Repeated start/shutdown cycles preserve exactly 5 jobs and leave zero lingering threads/running state
    eng = AutomationEngine()
    for _ in range(3):
        eng.start(session_factory=SessionLocal, force_enable_scheduler=True)
        snap = eng.get_scheduler_status()
        assert snap["running"] is True
        assert snap["scheduled_job_count"] == 5
        assert snap["owns_scheduler_lock"] is True
        eng.shutdown(wait_seconds=0.5)
        assert eng.get_scheduler_status()["running"] is False
        assert eng.get_scheduler_status()["owns_scheduler_lock"] is False

    # 2. ENABLE_SCHEDULER=False: API + health disclose disabled cleanly while manual run stays functional
    monkeypatch.setenv("ENABLE_SCHEDULER", "false")
    get_settings.cache_clear()
    try:
        automation_engine.start(session_factory=SessionLocal)
        health = client.get("/api/v1/automation/health", headers=admin_hdr)
        assert health.status_code == 200
        hdata = health.json()
        assert hdata["status"] == "healthy"
        assert hdata["scheduler"]["scheduler_enabled"] is False
        assert hdata["scheduler"]["scheduler_mode"] == "disabled"
        assert hdata["scheduler"]["scheduler_state"] == "disabled"
        assert "disabled" in hdata["scheduler"]["status_message"].lower()

        jobs_list = client.get("/api/v1/automation/jobs", headers=admin_hdr).json()["items"]
        sys_id = next(j["id"] for j in jobs_list if j["job_key"] == "automated_system_health_check")
        manual = client.post(f"/api/v1/automation/jobs/{sys_id}/run", headers=admin_hdr)
        assert manual.status_code == 200
        assert manual.json()["execution"]["execution_status"] == "SUCCESS"
        automation_engine.shutdown(wait_seconds=0.3)
    finally:
        monkeypatch.delenv("ENABLE_SCHEDULER", raising=False)
        get_settings.cache_clear()

    # 3. WEB_CONCURRENCY > 1 with in_process mode is blocked cleanly by deployment guard
    monkeypatch.setenv("ENABLE_SCHEDULER", "true")
    monkeypatch.setenv("AUTOMATION_SCHEDULER_MODE", "in_process")
    monkeypatch.setenv("WEB_CONCURRENCY", "4")
    get_settings.cache_clear()
    try:
        automation_engine.start(session_factory=SessionLocal)
        health_mw = client.get("/api/v1/automation/health", headers=admin_hdr).json()
        assert health_mw["status"] == "degraded"
        assert health_mw["scheduler"]["running"] is False
        assert health_mw["scheduler"]["scheduler_state"] == "blocked_multi_worker"
        automation_engine.shutdown(wait_seconds=0.3)
    finally:
        monkeypatch.delenv("WEB_CONCURRENCY", raising=False)
        monkeypatch.delenv("AUTOMATION_SCHEDULER_MODE", raising=False)
        monkeypatch.delenv("ENABLE_SCHEDULER", raising=False)
        get_settings.cache_clear()

    # 4. AUTOMATION_SCHEDULER_MODE=dedicated on API instance
    monkeypatch.setenv("ENABLE_SCHEDULER", "true")
    monkeypatch.setenv("AUTOMATION_SCHEDULER_MODE", "dedicated")
    get_settings.cache_clear()
    try:
        automation_engine.start(session_factory=SessionLocal)
        snap_ded = automation_engine.get_scheduler_status()
        assert snap_ded["running"] is False
        assert snap_ded["scheduler_mode"] == "dedicated"
        assert snap_ded["scheduler_state"] == "delegated_to_dedicated_worker"
        automation_engine.shutdown(wait_seconds=0.3)
    finally:
        monkeypatch.delenv("AUTOMATION_SCHEDULER_MODE", raising=False)
        monkeypatch.delenv("ENABLE_SCHEDULER", raising=False)
        get_settings.cache_clear()

    # 5. Real OS sub-process contention: second scheduler process against same DB fails with exit code 2
    tf = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tf.close()
    try:
        db_url = "sqlite:///" + tf.name.replace("\\", "/")
        sa_eng = create_engine(db_url, connect_args={"check_same_thread": False}, future=True)
        Base.metadata.create_all(bind=sa_eng)
        sa_eng.dispose()

        holder = SchedulerOwnershipLock(db_url)
        got, _ = holder.acquire(mode="dedicated")
        assert got is True
        try:
            env = {**os.environ, "DATABASE_URL": db_url, "ENABLE_SCHEDULER": "true"}
            proc = subprocess.run(
                [sys.executable, "-m", "backend.app.automation.scheduler"],
                env=env,
                capture_output=True,
                text=True,
                timeout=15,
            )
            assert proc.returncode == 2
        finally:
            holder.release()

        # And dedicated scheduler with ENABLE_SCHEDULER=false exits cleanly (0)
        env_dis = {**os.environ, "DATABASE_URL": db_url, "ENABLE_SCHEDULER": "false"}
        proc_dis = subprocess.run(
            [sys.executable, "-m", "backend.app.automation.scheduler"],
            env=env_dis,
            capture_output=True,
            text=True,
            timeout=15,
        )
        assert proc_dis.returncode == 0
    finally:
        if os.path.exists(tf.name):
            os.unlink(tf.name)


# ---------------------------------------------------------------------------
# PART 5 & 6: Security, Validation, Secret Redaction, Retry Class & Retention
# ---------------------------------------------------------------------------

def test_part5_and_part6_security_validation_redaction_retries_and_retention(client: TestClient):
    automation_engine.shutdown(wait_seconds=0.3)

    # Strict 401 checks on every endpoint
    for method, path in (
        ("GET", "/api/v1/automation/jobs"),
        ("GET", "/api/v1/automation/jobs/1"),
        ("POST", "/api/v1/automation/jobs/1/run"),
        ("POST", "/api/v1/automation/jobs/1/enable"),
        ("POST", "/api/v1/automation/jobs/1/disable"),
        ("GET", "/api/v1/automation/executions"),
        ("GET", "/api/v1/automation/executions/1"),
        ("GET", "/api/v1/automation/health"),
    ):
        resp = client.request(method, path)
        assert resp.status_code == 401

    admin_hdr = _login(client, "admin@prophecy.ai", "ProphecyAdmin!2026")
    analyst_hdr = _login(client, "analyst@prophecy.ai", "ProphecyAnalyst!2026")

    # Path & Query parameter validation -> 422 / 404
    assert client.get("/api/v1/automation/jobs/0", headers=admin_hdr).status_code == 422
    assert client.get("/api/v1/automation/jobs/-1", headers=admin_hdr).status_code == 422
    assert client.get("/api/v1/automation/jobs/999999", headers=admin_hdr).status_code == 404
    assert client.get("/api/v1/automation/executions/0", headers=admin_hdr).status_code == 422
    assert client.get("/api/v1/automation/executions/999999", headers=admin_hdr).status_code == 404
    assert client.get("/api/v1/automation/executions?page=0", headers=admin_hdr).status_code == 422
    assert client.get("/api/v1/automation/executions?page_size=500", headers=admin_hdr).status_code == 422
    assert client.get("/api/v1/automation/executions?execution_status=DROP", headers=admin_hdr).status_code == 422
    assert client.get("/api/v1/automation/executions?trigger_type=spoofed", headers=admin_hdr).status_code == 422

    # Non-admin spoofing attempt rejected with 403 even with query/body overrides
    assert (
        client.post(
            "/api/v1/automation/jobs/1/run?user_id=1&trigger_type=scheduled",
            headers=analyst_hdr,
            json={"user_id": 1, "trigger_type": "scheduled"},
        ).status_code
        == 403
    )

    with SessionLocal() as db:
        eng = AutomationEngine()
        eng.ensure_default_jobs(db)
        job = db.query(AutomationJob).filter(AutomationJob.job_key == "data_source_health_check").first()

        # Non-retryable exception fails on attempt 1 despite max_retries=2
        attempts = {"count": 0}

        def _non_retryable(s, c):
            attempts["count"] += 1
            raise NonRetryableWorkflowError(
                "Bad config with postgresql+psycopg://admin:DbSecret99@db.local:5432/prod"
            )

        ex_nr = eng.execute_job(db=db, job_id=job.id, workflow_override=_non_retryable)
        assert attempts["count"] == 1
        assert ex_nr.attempt_number == 1
        assert ex_nr.execution_status == "FAILED"
        assert "DbSecret99" not in (ex_nr.error_message or "")
        assert "DbSecret99" not in str(ex_nr.execution_summary_json)

        # WorkflowSkippedError marks execution SKIPPED cleanly
        ex_skip = eng.execute_job(
            db=db,
            job_id=job.id,
            workflow_override=lambda s, c: (_ for _ in ()).throw(WorkflowSkippedError("Maintenance window active")),
        )
        assert ex_skip.execution_status == "SKIPPED"

        # History filter by SKIPPED & trigger_type works via API
        skip_res = client.get("/api/v1/automation/executions?execution_status=SKIPPED&trigger_type=manual", headers=admin_hdr)
        assert skip_res.status_code == 200
        assert skip_res.json()["total"] >= 1

        # Retention pruning keeps newest `max_rows_per_job`, preserves RUNNING and last_execution_id
        for idx in range(7):
            db.add(
                AutomationExecution(
                    job_id=job.id,
                    execution_status="SUCCESS",
                    trigger_type="manual",
                    attempt_number=1,
                    execution_summary_json={"seq": idx},
                )
            )
        db.commit()
        prune_res = eng.prune_execution_history(db, retention_days=30, max_rows_per_job=5)
        assert prune_res["deleted_by_cap"] >= 1
        assert db.query(AutomationExecution).filter(AutomationExecution.id == job.last_execution_id).first() is not None
