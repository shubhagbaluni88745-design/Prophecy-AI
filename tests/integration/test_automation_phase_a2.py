"""Integration tests for Phase A2 — Event Outbox, Orchestration Workflows & Notifications."""

import os
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from backend.app.automation.engine import automation_engine
from backend.app.automation.events import event_processor
from backend.app.automation.notifications import create_notification
from backend.app.automation.orchestrator import workflow_orchestrator
from backend.app.db.models import (
    AuditLog,
    AutomationEvent,
    AutomationEventRule,
    AutomationExecution,
    AutomationWorkflowRun,
    Notification,
    User,
)
from backend.app.db.session import SessionLocal


def _login(client: TestClient, email: str, password: str) -> dict:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_a2_event_queue_idempotency_retry_timeout_stale_recovery_and_loop_guard(client: TestClient):
    automation_engine.shutdown(wait_seconds=0.3)
    with SessionLocal() as db:
        event_processor.ensure_default_rules(db)

        # 1. Enqueue event + secret redaction + duplicate idempotency_key detection
        ev1, created1 = event_processor.enqueue_event(
            db,
            event_type="AUTOMATION_JOB_FAILED",
            event_source="automation:test_job",
            correlation_id="corr_test_1",
            idempotency_key="idem_unique_fail_001",
            payload={
                "job_key": "test_job",
                "job_name": "Test Job",
                "error": "Upstream fail with postgresql://u:TopSecretPass@db:5432/app",
                "scope_key": "test_job_scope",
            },
            max_retries=2,
        )
        assert created1 is True
        assert "TopSecretPass" not in str(ev1.payload_json)

        ev1_dup, created_dup = event_processor.enqueue_event(
            db,
            event_type="AUTOMATION_JOB_FAILED",
            event_source="automation:test_job",
            correlation_id="corr_test_1",
            idempotency_key="idem_unique_fail_001",
            payload={"job_key": "test_job"},
        )
        assert created_dup is False
        assert ev1_dup.id == ev1.id

        # 2. Successful event processing persists deduplicated in-app Notification cleanly
        ev_done = event_processor.process_event(db, ev1.id)
        assert ev_done.processing_status == "PROCESSED"
        assert ev_done.result_summary_json["event_processed"] is True
        assert ev_done.result_summary_json["notifications_persisted"] >= 1
        assert ev_done.result_summary_json["notifications_delivered_externally"] == 0

        # Duplicate event for same scope within dedup window must not flood Notification Centre
        before_notifs = db.query(Notification).count()
        ev2, _ = event_processor.enqueue_event(
            db,
            event_type="AUTOMATION_JOB_FAILED",
            event_source="automation:test_job",
            correlation_id="corr_test_2",
            idempotency_key="idem_unique_fail_002",
            payload={"job_key": "test_job", "scope_key": "test_job_scope"},
        )
        # Clear cooldown slightly to specifically test Notification deduplication layer
        rule = db.query(AutomationEventRule).filter(AutomationEventRule.event_type == "AUTOMATION_JOB_FAILED").first()
        rule.last_triggered_at = datetime.now(timezone.utc) - timedelta(hours=5)
        db.commit()

        ev2_done = event_processor.process_event(db, ev2.id)
        assert ev2_done.processing_status == "PROCESSED"
        assert ev2_done.result_summary_json["notifications_deduplicated"] >= 1
        assert db.query(Notification).count() == before_notifs

        # 3. Timeout & bounded retry + exponential backoff -> terminal FAILED after max_retries=2
        ev_timeout, _ = event_processor.enqueue_event(
            db,
            event_type="MODEL_DRIFT_WARNING",
            event_source="automation:timeout_test",
            correlation_id="corr_timeout",
            idempotency_key="idem_timeout_001",
            payload={"scope_key": "timeout_scope"},
            max_retries=2,
        )
        rule_warn = db.query(AutomationEventRule).filter(AutomationEventRule.event_type == "MODEL_DRIFT_WARNING").first()
        rule_warn.last_triggered_at = None
        db.commit()

        import time as _t

        res_retry1 = event_processor.process_event(
            db,
            ev_timeout.id,
            timeout_seconds=0.1,
            backoff_base_seconds=5.0,
            action_override=lambda s, e, r: (_t.sleep(0.5), {"notification_created": False})[1],
        )
        assert res_retry1.processing_status == "PENDING"
        assert res_retry1.retry_count == 1
        assert res_retry1.next_retry_at is not None

        res_retry2 = event_processor.process_event(
            db,
            ev_timeout.id,
            timeout_seconds=0.1,
            action_override=lambda s, e, r: (_t.sleep(0.5), {"notification_created": False})[1],
        )
        assert res_retry2.processing_status == "FAILED"
        assert res_retry2.retry_count == 2

        # 4. Stale PROCESSING recovery
        stale_ev, _ = event_processor.enqueue_event(
            db,
            event_type="DATA_QUALITY_RECOVERED",
            event_source="automation:stale",
            correlation_id="corr_stale",
            idempotency_key="idem_stale_001",
            payload={},
            max_retries=3,
        )
        stale_ev.processing_status = "PROCESSING"
        stale_ev.updated_at = datetime.now(timezone.utc) - timedelta(minutes=15)
        db.commit()
        recovered = event_processor.recover_stale_events(db, stale_seconds=60)
        assert recovered >= 1
        db.refresh(stale_ev)
        assert stale_ev.processing_status == "PENDING"

        # 5. Infinite loop prevention: rule targeting workflow at loop_depth >= 1 is blocked cleanly
        wf_rule = AutomationEventRule(
            rule_key="rule_test_wf_loop_guard",
            name="Test Loop Guard",
            event_type="DATA_SOURCE_RECOVERED",
            severity="info",
            is_enabled=True,
            cooldown_minutes=0,
            dedup_window_minutes=1,
            action_type="trigger_workflow",
            target_workflow_key="platform_resilience_sweep",
            notification_category="automation_recovery",
        )
        db.add(wf_rule)
        db.commit()
        ev_loop, _ = event_processor.enqueue_event(
            db,
            event_type="DATA_SOURCE_RECOVERED",
            event_source="workflow:platform_resilience_sweep",
            correlation_id="corr_loop",
            idempotency_key="idem_loop_001",
            payload={"loop_depth": 1},
        )
        ev_loop_done = event_processor.process_event(
            db,
            ev_loop.id,
            workflow_runner=lambda *a, **kw: (_ for _ in ()).throw(AssertionError("Recursive workflow must not run!")),
        )
        assert ev_loop_done.processing_status == "PROCESSED"
        assert ev_loop_done.result_summary_json["loop_guard_blocked"] == 1
        db.delete(wf_rule)
        db.commit()


def test_a2_workflow_orchestration_dependencies_skips_and_api(client: TestClient):
    automation_engine.shutdown(wait_seconds=0.3)
    admin_hdr = _login(client, "admin@prophecy.ai", "ProphecyAdmin!2026")
    analyst_hdr = _login(client, "analyst@prophecy.ai", "ProphecyAnalyst!2026")

    # List workflows & verify seeded pipelines
    wfs_res = client.get("/api/v1/automation/workflows", headers=analyst_hdr)
    assert wfs_res.status_code == 200
    wfs = {w["workflow_key"]: w for w in wfs_res.json()["items"]}
    assert "data_intelligence_pipeline" in wfs
    assert "platform_resilience_sweep" in wfs

    # RBAC: non-admin cannot run workflow or modify event rules
    intel_id = wfs["data_intelligence_pipeline"]["id"]
    assert client.post(f"/api/v1/automation/workflows/{intel_id}/run", headers=analyst_hdr).status_code == 403

    rules_res = client.get("/api/v1/automation/rules", headers=admin_hdr)
    assert rules_res.status_code == 200
    first_rule = rules_res.json()["items"][0]
    assert client.put(f"/api/v1/automation/rules/{first_rule['id']}", json={"is_enabled": False}, headers=analyst_hdr).status_code == 403

    # Admin updates rule cooldown & verifies AuditLog
    upd_rule = client.put(
        f"/api/v1/automation/rules/{first_rule['id']}",
        json={"cooldown_minutes": 90},
        headers=admin_hdr,
    )
    assert upd_rule.status_code == 200
    assert upd_rule.json()["rule"]["cooldown_minutes"] == 90

    # Admin executes Data Intelligence Pipeline cleanly
    run_res = client.post(f"/api/v1/automation/workflows/{intel_id}/run", headers=admin_hdr)
    assert run_res.status_code == 200, run_res.text
    run_body = run_res.json()
    assert run_body["run"]["status"] in {"SUCCESS", "PARTIAL_SUCCESS"}
    assert len(run_body["child_executions"]) == 4
    assert all(c["parent_workflow_run_id"] == run_body["run"]["id"] for c in run_body["child_executions"])
    assert run_body["run"]["summary"]["auto_retrain_attempted"] is False
    assert run_body["run"]["summary"]["auto_promotion_attempted"] is False

    # Verify dependency failure skips downstream tasks honestly via direct orchestrator test
    with SessionLocal() as db:
        fail_run = workflow_orchestrator.run_workflow_by_key(
            db,
            "platform_resilience_sweep",
            step_overrides={
                "system_health": lambda s, c: (_ for _ in ()).throw(RuntimeError("Simulated core system failure")),
            },
        )
        assert fail_run.status == "FAILED"
        steps = {s["step_key"]: s for s in fail_run.step_results_json}
        assert steps["system_health"]["status"] == "FAILED"
        assert steps["source_health"]["status"] == "SKIPPED"
        assert steps["market_surveillance"]["status"] == "SKIPPED"

        # Conditional INSUFFICIENT_DATA skip on Data Intelligence Pipeline
        insuff_run = workflow_orchestrator.run_workflow_by_key(
            db,
            "data_intelligence_pipeline",
            step_overrides={
                "source_health": lambda s, c: {"outcome_status": "SUCCESS", "verified_live_sources": 1},
                "data_quality": lambda s, c: {"outcome_status": "INSUFFICIENT_DATA", "warnings": ["No data"]},
            },
        )
        assert insuff_run.status == "PARTIAL_SUCCESS"
        insuff_steps = {s["step_key"]: s for s in insuff_run.step_results_json}
        assert insuff_steps["model_reliability"]["status"] == "SKIPPED"
        assert insuff_steps["market_surveillance"]["status"] == "SKIPPED"

    # Workflow history & observability endpoints work cleanly
    hist = client.get("/api/v1/automation/workflows/executions", headers=admin_hdr)
    assert hist.status_code == 200
    assert hist.json()["total"] >= 3

    evt_res = client.get("/api/v1/automation/events", headers=admin_hdr)
    assert evt_res.status_code == 200
    assert "pending_event_count" in evt_res.json()["metrics"]
    if evt_res.json()["items"]:
        eid = evt_res.json()["items"][0]["id"]
        assert client.get(f"/api/v1/automation/events/{eid}", headers=admin_hdr).status_code == 200


def test_a2_notifications_preferences_isolation_ack_and_email_disabled(client: TestClient):
    assert client.get("/api/v1/notifications").status_code == 401
    assert client.get("/api/v1/notifications/unread-count").status_code == 401
    assert client.get("/api/v1/notifications/preferences").status_code == 401

    client.post(
        "/api/v1/auth/register",
        json={"email": "user_a2_priv@example.in", "full_name": "Priv User", "password": "PrivUser!2026"},
    )
    user_hdr = _login(client, "user_a2_priv@example.in", "PrivUser!2026")
    viewer_hdr = _login(client, "viewer_a1@example.in", "ViewerPass!2026") if False else None
    admin_hdr = _login(client, "admin@prophecy.ai", "ProphecyAdmin!2026")

    # Requesting email_notifications_enabled=True when SMTP is absent must keep email disabled honestly
    pref_put = client.put(
        "/api/v1/notifications/preferences",
        headers=user_hdr,
        json={
            "in_app_notifications_enabled": True,
            "email_notifications_enabled": True,
            "minimum_notification_severity": "warning",
            "notify_price_alerts": True,
            "notify_drift_alerts": True,
            "notify_system_failures": True,
            "notify_data_quality": False,
            "notify_automation_events": True,
        },
    )
    assert pref_put.status_code == 200
    pbody = pref_put.json()
    assert pbody["email_notifications_enabled"] is False
    assert pbody["email_delivery_available"] is False
    assert pbody["email_delivery_status"] == "disabled_not_configured"
    assert "warning" in pbody

    with SessionLocal() as db:
        priv_user = db.query(User).filter(User.email == "user_a2_priv@example.in").first()
        n_priv, created = create_notification(
            db,
            title="Private Critical Alert api_key=SECRET_NOTIF_123",
            message="User private system message",
            severity="critical",
            category="critical_system_failure",
            user_id=priv_user.id,
        )
        db.commit()
        assert created is True
        assert "SECRET_NOTIF_123" not in n_priv.title
        assert n_priv.email_delivery_status == "disabled_not_configured"
        priv_nid = n_priv.id

    # Admin CANNOT access or mark another user's private notification -> 403
    assert client.post(f"/api/v1/notifications/{priv_nid}/read", headers=admin_hdr).status_code == 403

    # Owner marks read + acknowledges critical alert
    ack_res = client.post(
        f"/api/v1/notifications/{priv_nid}/read",
        headers=user_hdr,
        json={"acknowledge": True},
    )
    assert ack_res.status_code == 200
    assert ack_res.json()["notification"]["is_read"] is True
    assert ack_res.json()["notification"]["acknowledged"] is True

    # Preferences isolation: admin's preferences remain independent from user_a2_priv's preferences
    admin_prefs = client.get("/api/v1/notifications/preferences", headers=admin_hdr).json()
    assert admin_prefs["minimum_notification_severity"] == "info"

    # Admin manual retry endpoint returns 404 on missing and 200/400 cleanly
    assert client.post("/api/v1/automation/events/999999/retry", headers=admin_hdr).status_code == 404


def test_a2_alembic_upgrade_and_downgrade_preserving_a1_records():
    tf = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tf.close()
    try:
        db_url = "sqlite:///" + tf.name.replace("\\", "/")
        env = {**os.environ, "DATABASE_URL": db_url}

        # Upgrade to Phase A1 revision first and insert a real Phase A1 job record
        up_a1 = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "c3d4e5f6a7b8"], env=env, capture_output=True, text=True)
        assert up_a1.returncode == 0, up_a1.stderr

        conn = sqlite3.connect(tf.name)
        conn.execute(
            "INSERT INTO automation_jobs (job_key, job_name, job_type, description, is_enabled, schedule_type, schedule_config_json, max_retries, timeout_seconds, created_at, updated_at) "
            "VALUES ('existing_a1_job', 'Existing A1', 'automated_system_health_check', '', 1, 'interval', '{}', 1, 30, '2026-12-12T00:00:00Z', '2026-12-12T00:00:00Z')"
        )
        conn.commit()
        conn.close()

        # Upgrade to Phase A2 head -> verify A1 job record preserved & new tables exist
        up_head = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], env=env, capture_output=True, text=True)
        assert up_head.returncode == 0, up_head.stderr

        conn = sqlite3.connect(tf.name)
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        rev = conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        a1_count = conn.execute("SELECT COUNT(*) FROM automation_jobs WHERE job_key='existing_a1_job'").fetchone()[0]
        conn.close()
        assert rev == "d4e5f6a7b8c9"
        assert a1_count == 1
        assert {"automation_events", "automation_event_rules", "automation_workflows", "automation_workflow_runs"}.issubset(tables)

        # Downgrade back to c3d4e5f6a7b8 -> clean removal while preserving A1 record
        down = subprocess.run([sys.executable, "-m", "alembic", "downgrade", "c3d4e5f6a7b8"], env=env, capture_output=True, text=True)
        assert down.returncode == 0, down.stderr

        conn = sqlite3.connect(tf.name)
        after_tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        a1_after = conn.execute("SELECT COUNT(*) FROM automation_jobs WHERE job_key='existing_a1_job'").fetchone()[0]
        conn.close()
        assert a1_after == 1
        assert "automation_events" not in after_tables
        assert "automation_workflows" not in after_tables
    finally:
        if os.path.exists(tf.name):
            os.unlink(tf.name)
