"""Integration tests for Phase A1 — Central Automation Foundation."""

import os
import sqlite3
import subprocess
import sys
import tempfile

from fastapi.testclient import TestClient

from backend.app.automation.engine import AlreadyRunningError, AutomationEngine
from backend.app.db.models import AuditLog, AutomationExecution, AutomationJob
from backend.app.db.session import SessionLocal


def _login(client: TestClient, email: str, password: str) -> dict:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_automation_job_registration_is_idempotent_and_rbac_enforced(client: TestClient):
    # Unauthenticated blocked cleanly
    assert client.get("/api/v1/automation/jobs").status_code == 401
    assert client.get("/api/v1/automation/executions").status_code == 401
    assert client.get("/api/v1/automation/health").status_code == 401

    # Register viewer account
    client.post(
        "/api/v1/auth/register",
        json={"email": "viewer_a1@example.in", "full_name": "Viewer A1", "password": "ViewerPass!2026"},
    )
    viewer_hdr = _login(client, "viewer_a1@example.in", "ViewerPass!2026")
    analyst_hdr = _login(client, "analyst@prophecy.ai", "ProphecyAnalyst!2026")
    admin_hdr = _login(client, "admin@prophecy.ai", "ProphecyAdmin!2026")

    # Viewer/analyst can read jobs & health, but are forbidden from mutating/running administrative jobs
    jobs_res = client.get("/api/v1/automation/jobs", headers=admin_hdr)
    assert jobs_res.status_code == 200
    payload = jobs_res.json()
    assert payload["summary"]["total_jobs"] == 5
    keys = {j["job_key"] for j in payload["items"]}
    assert keys == {
        "data_source_health_check",
        "data_quality_monitoring",
        "model_reliability_monitoring",
        "market_surveillance",
        "automated_system_health_check",
    }

    first_job_id = payload["items"][0]["id"]
    assert client.post(f"/api/v1/automation/jobs/{first_job_id}/run", headers=viewer_hdr).status_code == 403
    assert client.post(f"/api/v1/automation/jobs/{first_job_id}/run", headers=analyst_hdr).status_code == 403
    assert client.post(f"/api/v1/automation/jobs/{first_job_id}/disable", headers=viewer_hdr).status_code == 403
    assert client.post(f"/api/v1/automation/jobs/{first_job_id}/enable", headers=analyst_hdr).status_code == 403

    # Repeated idempotent registration does NOT create duplicates
    with SessionLocal() as db:
        engine = AutomationEngine()
        engine.ensure_default_jobs(db)
        assert db.query(AutomationJob).count() == 5


def test_automation_all_5_workflows_manual_run_history_and_enable_disable(client: TestClient):
    admin_hdr = _login(client, "admin@prophecy.ai", "ProphecyAdmin!2026")
    jobs = client.get("/api/v1/automation/jobs", headers=admin_hdr).json()["items"]
    by_key = {j["job_key"]: j for j in jobs}

    # Execute all 5 workflows manually and assert structured truthful outputs
    for key in (
        "data_source_health_check",
        "data_quality_monitoring",
        "model_reliability_monitoring",
        "market_surveillance",
        "automated_system_health_check",
    ):
        jid = by_key[key]["id"]
        res = client.post(f"/api/v1/automation/jobs/{jid}/run", headers=admin_hdr)
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["execution"]["execution_status"] == "SUCCESS"
        assert data["execution"]["trigger_type"] == "manual"
        assert data["execution"]["duration_ms"] >= 0
        assert data["job"]["last_execution_status"] == "SUCCESS"

    # Specific truthfulness assertions per workflow
    ds_detail = client.get(f"/api/v1/automation/jobs/{by_key['data_source_health_check']['id']}", headers=admin_hdr).json()
    ds_summary = ds_detail["recent_executions"][0]["execution_summary"]
    assert ds_summary["verified_live_sources"] == 0
    assert ds_summary["stale_or_unavailable_count"] >= 1

    model_detail = client.get(f"/api/v1/automation/jobs/{by_key['model_reliability_monitoring']['id']}", headers=admin_hdr).json()
    assert model_detail["recent_executions"][0]["execution_summary"]["auto_promotion_attempted"] is False

    surv_detail = client.get(f"/api/v1/automation/jobs/{by_key['market_surveillance']['id']}", headers=admin_hdr).json()
    assert "synthetic_anomaly_records" in surv_detail["recent_executions"][0]["execution_summary"]

    # Pagination & detail endpoint
    page1 = client.get("/api/v1/automation/executions?page=1&page_size=2", headers=admin_hdr)
    assert page1.status_code == 200
    assert page1.json()["total"] >= 5
    assert len(page1.json()["items"]) == 2
    first_exec_id = page1.json()["items"][0]["id"]
    ex_detail = client.get(f"/api/v1/automation/executions/{first_exec_id}", headers=admin_hdr)
    assert ex_detail.status_code == 200 and ex_detail.json()["id"] == first_exec_id

    # Disable then Re-enable a job & verify AuditLog
    sys_id = by_key["automated_system_health_check"]["id"]
    dis_res = client.post(f"/api/v1/automation/jobs/{sys_id}/disable", headers=admin_hdr)
    assert dis_res.status_code == 200
    assert dis_res.json()["job"]["is_enabled"] is False
    assert dis_res.json()["job"]["status"] == "DISABLED"
    assert dis_res.json()["job"]["next_execution_at"] is None

    en_res = client.post(f"/api/v1/automation/jobs/{sys_id}/enable", headers=admin_hdr)
    assert en_res.status_code == 200
    assert en_res.json()["job"]["is_enabled"] is True
    assert en_res.json()["job"]["next_execution_at"] is not None

    # Automation health endpoint works cleanly
    hl = client.get("/api/v1/automation/health", headers=admin_hdr)
    assert hl.status_code == 200
    assert hl.json()["status"] == "healthy"
    assert hl.json()["registered_jobs"] == 5

    with SessionLocal() as db:
        actions = {a.action for a in db.query(AuditLog).all()}
        assert "automation_job_manual_run" in actions
        assert "automation_job_disabled" in actions
        assert "automation_job_enabled" in actions


def test_automation_retry_failure_isolation_overlap_prevention_and_scheduler_lifecycle(client: TestClient):
    from backend.app.automation.engine import automation_engine

    # Release global app scheduler lock so this isolated engine lifecycle test can acquire ownership cleanly
    automation_engine.shutdown(wait_seconds=0.5)
    eng = AutomationEngine()
    eng.start(session_factory=SessionLocal, force_enable_scheduler=True)
    try:
        status_snap = eng.get_scheduler_status()
        assert status_snap["running"] is True
        assert status_snap["scheduled_job_count"] == 5

        # Repeated start() must not duplicate jobs
        eng.start(session_factory=SessionLocal, force_enable_scheduler=True)
        assert eng.get_scheduler_status()["scheduled_job_count"] == 5

        with SessionLocal() as db:
            job = db.query(AutomationJob).filter(AutomationJob.job_key == "automated_system_health_check").first()
            assert job is not None

            # 1. Transient error -> succeeds on retry (attempt 2)
            attempts = {"n": 0}

            def _flaky_ok(session, ctx):
                attempts["n"] += 1
                if attempts["n"] == 1:
                    raise RuntimeError("transient connection hiccup")
                return {"recovered": True}

            ex_retry = eng.execute_job(
                db=db,
                job_id=job.id,
                trigger_type="scheduled",
                workflow_override=_flaky_ok,
                retry_backoff_seconds=0.01,
            )
            assert ex_retry.execution_status == "SUCCESS"
            assert ex_retry.attempt_number == 2
            assert ex_retry.trigger_type == "scheduled"

            # 2. Persistent error redacts secret & records FAILED without crashing engine/app
            def _always_fail(session, ctx):
                raise RuntimeError("Upstream error with api-key=SECRET_AUTOMATION_KEY_999")

            ex_fail = eng.execute_job(
                db=db,
                job_id=job.id,
                trigger_type="manual",
                workflow_override=_always_fail,
                retry_backoff_seconds=0.01,
            )
            assert ex_fail.execution_status == "FAILED"
            assert ex_fail.attempt_number == 1 + job.max_retries
            assert "SECRET_AUTOMATION_KEY_999" not in (ex_fail.error_message or "")

            # 3. Duplicate/overlapping execution prevented both in-engine & via API (409 Conflict)
            in_flight = AutomationExecution(
                job_id=job.id,
                execution_status="RUNNING",
                trigger_type="scheduled",
                attempt_number=1,
            )
            db.add(in_flight)
            db.commit()

            try:
                eng.execute_job(db=db, job_id=job.id, trigger_type="scheduled")
                assert False, "Expected AlreadyRunningError"
            except AlreadyRunningError:
                pass

            admin_hdr = _login(client, "admin@prophecy.ai", "ProphecyAdmin!2026")
            conflict_res = client.post(f"/api/v1/automation/jobs/{job.id}/run", headers=admin_hdr)
            assert conflict_res.status_code == 409

            # Startup recovery clears stale RUNNING executions cleanly
            eng.ensure_default_jobs(db)
            db.refresh(in_flight)
            assert in_flight.execution_status == "FAILED"
    finally:
        eng.shutdown()
        assert eng.get_scheduler_status()["running"] is False


def test_automation_alembic_upgrade_and_downgrade_reversibility():
    tf = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tf.close()
    try:
        db_url = "sqlite:///" + tf.name.replace("\\", "/")
        env = {**os.environ, "DATABASE_URL": db_url}
        up = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], env=env, capture_output=True, text=True)
        assert up.returncode == 0, up.stderr

        down = subprocess.run([sys.executable, "-m", "alembic", "downgrade", "b2c3d4e5f6a7"], env=env, capture_output=True, text=True)
        assert down.returncode == 0, down.stderr

        conn = sqlite3.connect(tf.name)
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        conn.close()
        assert "automation_jobs" not in tables
        assert "automation_executions" not in tables
    finally:
        if os.path.exists(tf.name):
            os.unlink(tf.name)
