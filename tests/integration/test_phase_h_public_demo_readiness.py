"""Phase H1-H4 Public Demo Readiness, Security Hardening & Safe Database Prep Tests."""

from __future__ import annotations

import os
from pathlib import Path
import sqlite3
import subprocess
import sys

from fastapi.testclient import TestClient
import pytest

from backend.app.core.config import get_settings, resolve_artifact_path
from backend.app.db.models import DataQualityResult, DataSource, User
from backend.app.db.session import SessionLocal
from data_engine.pipeline.demo_generator import seed_synthetic_demo_data


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    tok = client.post("/api/v1/auth/login", json={"email": email, "password": password}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_h_resolve_artifact_path_cross_platform_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    artifact = tmp_path / "CrossHostModel_v1.joblib"
    artifact.write_bytes(b"stub-model-artifact")
    monkeypatch.setenv("MODEL_ARTIFACTS_DIR", str(tmp_path))
    get_settings.cache_clear()
    try:
        win_path = r"C:\nonexistent-build-host\artifacts\CrossHostModel_v1.joblib"
        resolved = resolve_artifact_path(win_path)
        assert resolved is not None
        assert resolved.resolve() == artifact.resolve()
    finally:
        get_settings.cache_clear()


def test_h_production_seed_never_creates_hardcoded_dev_passwords(monkeypatch: pytest.MonkeyPatch):
    # Point a temporary session at an isolated empty in-memory-like temp SQLite DB with APP_ENV=production
    import tempfile
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from backend.app.db.base import Base
    from data_engine.pipeline.demo_generator import seed_geography_and_sources

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        db_file = tf.name

    eng = create_engine(f"sqlite:///{Path(db_file).as_posix()}", future=True)
    try:
        Base.metadata.create_all(bind=eng)
        LocalSess = sessionmaker(bind=eng, future=True)
        monkeypatch.setenv("APP_ENV", "production")
        monkeypatch.setenv("SECRET_KEY", "a" * 64)
        monkeypatch.setenv("CORS_ORIGINS", "https://prophecy-ai.pages.dev")
        monkeypatch.delenv("DEMO_ADMIN_PASSWORD", raising=False)
        monkeypatch.delenv("DEMO_ANALYST_PASSWORD", raising=False)
        monkeypatch.delenv("DEMO_VIEWER_PASSWORD", raising=False)
        get_settings.cache_clear()

        with LocalSess() as db:
            seed_geography_and_sources(db)
            seed_synthetic_demo_data(db)
            assert db.query(User).count() == 0
    finally:
        eng.dispose()
        get_settings.cache_clear()
        if os.path.exists(db_file):
            os.remove(db_file)


def test_h_data_health_redacts_raw_payload_and_model_health_redacts_uri_in_prod(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    analyst_h = _login(client, "analyst@prophecy.ai", "ProphecyAnalyst!2026")
    with SessionLocal() as db:
        src = db.query(DataSource).first()
        dq = DataQualityResult(
            source_id=src.id,
            entity_type="property_listing",
            record_ref="H-TEST-REDACT-01",
            check_name="h_test_check",
            status="quarantined",
            severity="low",
            details="Redaction regression check",
            raw_payload_json={"secret_field": "internal-only-payload"},
        )
        db.add(dq)
        db.commit()
        dq_id = dq.id

    try:
        anon_res = client.get("/api/v1/system/data-health")
        assert anon_res.status_code == 200
        anon_items = anon_res.json()["quarantined_records"]
        match_anon = [x for x in anon_items if x["record_ref"] == "H-TEST-REDACT-01"]
        assert match_anon and match_anon[0]["raw_payload"] is None

        auth_res = client.get("/api/v1/system/data-health", headers=analyst_h)
        assert auth_res.status_code == 200
        auth_items = auth_res.json()["quarantined_records"]
        match_auth = [x for x in auth_items if x["record_ref"] == "H-TEST-REDACT-01"]
        assert match_auth and match_auth[0]["raw_payload"] == {"secret_field": "internal-only-payload"}

        monkeypatch.setenv("APP_ENV", "production")
        monkeypatch.setenv("SECRET_KEY", "a" * 64)
        monkeypatch.setenv("CORS_ORIGINS", "https://prophecy-ai.pages.dev")
        get_settings.cache_clear()
        mh = client.get("/api/v1/system/model-health")
        assert mh.status_code == 200
        assert "(redacted)" in mh.json()["mlflow_tracking_uri"]
    finally:
        get_settings.cache_clear()
        with SessionLocal() as db:
            db.query(DataQualityResult).filter(DataQualityResult.id == dq_id).delete()
            db.commit()


def test_h_prepare_public_demo_db_script_isolated_clean_counts(tmp_path: Path):
    db_path = tmp_path / "public_demo_isolated.db"
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    env["APP_ENV"] = "production"
    env["SECRET_KEY"] = "b" * 64
    env["CORS_ORIGINS"] = "https://prophecy-ai.pages.dev"
    env.pop("DEMO_ADMIN_PASSWORD", None)
    env.pop("DEMO_ANALYST_PASSWORD", None)
    env.pop("DEMO_VIEWER_PASSWORD", None)

    up = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], env=env, capture_output=True, text=True)
    assert up.returncode == 0, up.stderr

    # Execute safe demo prep without heavy model training in subprocess test
    prep = subprocess.run(
        [
            sys.executable,
            "-c",
            "from scripts.prepare_public_demo_db import prepare_demo_database; "
            "res = prepare_demo_database(train_models=False); "
            "c = res['counts']; "
            "assert c['states'] == 36 and c['districts'] == 85 and c['cities'] == 89 and c['localities'] == 23; "
            "assert c['verified_property_listings'] == 0 and c['verified_transactions'] == 0; "
            "assert c['users_count'] == 0 and c['cities_ready_for_real_data_training'] == 0",
        ],
        env=env,
        capture_output=True,
        text=True,
    )
    assert prep.returncode == 0, prep.stderr + "\n" + prep.stdout

    conn = sqlite3.connect(str(db_path))
    try:
        assert conn.execute("SELECT COUNT(*) FROM quarantined_records").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM agent_conversations").fetchone()[0] == 0
    finally:
        conn.close()


def test_h5_prepare_public_demo_db_refuses_protected_sqlite_and_backups():
    from scripts.prepare_public_demo_db import _assert_safe_target_database

    with pytest.raises(RuntimeError, match="prophecy_dev.db"):
        _assert_safe_target_database("sqlite:///./prophecy_dev.db")
    with pytest.raises(RuntimeError, match="backups/"):
        _assert_safe_target_database("sqlite:///./backups/prophecy_dev_pre_d4_1.db")


def test_h5_official_datasets_redacts_reviewer_email_and_local_path_for_non_privileged(client: TestClient):
    from backend.app.db.models import OfficialDataset

    analyst_h = _login(client, "analyst@prophecy.ai", "ProphecyAnalyst!2026")
    viewer_h = _login(client, "viewer@prophecy.ai", "ProphecyViewer!2026")

    with SessionLocal() as db:
        ds = db.query(OfficialDataset).filter(OfficialDataset.dataset_key == "lgd_states_uts_master").one()
        orig_email = ds.approved_by_email
        ds.approved_by_email = "reviewer@prophecy.ai"
        db.commit()
        ds_key = ds.dataset_key

    try:
        anon_ds = next(x for x in client.get("/api/v1/system/official-datasets").json()["datasets"] if x["dataset_key"] == ds_key)
        assert anon_ds["approved_by_email"] is None
        assert anon_ds["local_file_path"] is None

        view_ds = next(x for x in client.get("/api/v1/system/official-datasets", headers=viewer_h).json()["datasets"] if x["dataset_key"] == ds_key)
        assert view_ds["approved_by_email"] is None
        assert view_ds["local_file_path"] is None

        auth_ds = next(x for x in client.get("/api/v1/system/official-datasets", headers=analyst_h).json()["datasets"] if x["dataset_key"] == ds_key)
        assert auth_ds["approved_by_email"] == "reviewer@prophecy.ai"
        assert auth_ds["local_file_path"] == "data/national/states_and_uts.csv"
    finally:
        with SessionLocal() as db:
            ds = db.query(OfficialDataset).filter(OfficialDataset.dataset_key == ds_key).one()
            ds.approved_by_email = orig_email
            db.commit()


def test_h5_agent_history_blocks_anonymous_cross_visitor_listing(client: TestClient):
    q = client.post("/api/v1/agent/query", json={"query": "Private anonymous visitor query H5"})
    assert q.status_code == 200
    sid = q.json()["session_id"]

    # Calling /history anonymously without session_id must NOT expose anonymous queries
    anon_all = client.get("/api/v1/agent/history")
    assert anon_all.status_code == 200
    assert anon_all.json()["items"] == []

    # Calling /history with the caller's own session_id still works
    own_sess = client.get(f"/api/v1/agent/history?session_id={sid}")
    assert own_sess.status_code == 200
    assert any("Private anonymous visitor query H5" in i["user_query"] for i in own_sess.json()["items"])
