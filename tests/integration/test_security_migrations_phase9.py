"""Integration & security verification tests for Phase 9 — Migrations, Config Validation, Auth, API Security & SSRF."""

import os
import sqlite3
import subprocess
import sys
import tempfile

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import Settings, validate_runtime_security
from backend.app.core.logging import redact_secrets
from data_engine.connectors.base import validate_external_url


def test_phase9_alembic_upgrade_downgrade_on_fresh_database():
    tf = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tf.close()
    try:
        db_url = "sqlite:///" + tf.name.replace("\\", "/")
        env = {**os.environ, "DATABASE_URL": db_url}

        up = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            env=env,
            capture_output=True,
            text=True,
        )
        assert up.returncode == 0, up.stderr

        conn = sqlite3.connect(tf.name)
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        rev = conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        conn.close()

        assert rev == "f0a1b2c3d4e5"
        for expected in (
            "districts",
            "rental_observations",
            "quarantined_records",
            "official_datasets",
            "dataset_authorization_reviews",
            "preview_confirmation_tokens",
            "acquisition_attempts",
            "automation_jobs",
            "automation_executions",
            "automation_events",
            "automation_event_rules",
            "automation_workflows",
            "automation_workflow_runs",
            "market_scenarios",
            "user_preferences",
            "watchlist_localities",
            "saved_searches",
            "generated_reports",
        ):
            assert expected in tables

        # Downgrade Phase 7/8 migration and verify clean removal, then re-upgrade
        down = subprocess.run(
            [sys.executable, "-m", "alembic", "downgrade", "e47d0b581e2a"],
            env=env,
            capture_output=True,
            text=True,
        )
        assert down.returncode == 0, down.stderr
        conn = sqlite3.connect(tf.name)
        after_down = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        conn.close()
        assert "market_scenarios" not in after_down
        assert "user_preferences" not in after_down

        up2 = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            env=env,
            capture_output=True,
            text=True,
        )
        assert up2.returncode == 0, up2.stderr
    finally:
        if os.path.exists(tf.name):
            os.unlink(tf.name)


def test_phase9_production_config_fail_fast_validation():
    # Rejects insecure default key in production
    weak_prod = Settings(
        APP_ENV="production",
        SECRET_KEY="dev-only-insecure-secret-key-change-in-production-32bytes",
        CORS_ORIGINS="https://prophecy.example.com",
    )
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        validate_runtime_security(weak_prod)

    # Rejects wildcard CORS in production
    wildcard_prod = Settings(
        APP_ENV="production",
        SECRET_KEY="9f4b2c7e1a8d043e6c2b1f7a9e0d3c5b8a7f6e5d4c3b2a10987654321fedcba9",
        CORS_ORIGINS="*",
    )
    with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
        validate_runtime_security(wildcard_prod)

    # Passes cleanly with valid cryptographic secret & explicit HTTPS origin
    valid_prod = Settings(
        APP_ENV="production",
        SECRET_KEY="9f4b2c7e1a8d043e6c2b1f7a9e0d3c5b8a7f6e5d4c3b2a10987654321fedcba9",
        CORS_ORIGINS="https://prophecy.example.com",
        ALLOW_SYNTHETIC_DEMO_DATA=False,
    )
    assert valid_prod.docs_enabled is False
    assert validate_runtime_security(valid_prod) == []


def test_phase9_api_security_headers_body_limit_refresh_and_password_policy(client: TestClient):
    # 1. Health check includes schema_revision and database_connected
    health = client.get("/health")
    assert health.status_code == 200
    hjson = health.json()
    assert hjson["database_connected"] is True
    assert "schema_revision" in hjson

    # 2. Security headers verified
    assert health.headers.get("X-Content-Type-Options") == "nosniff"
    assert health.headers.get("X-Frame-Options") == "DENY"
    assert health.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    assert "Permissions-Policy" in health.headers

    # 3. Weak password without digits rejected at registration
    weak_reg = client.post(
        "/api/v1/auth/register",
        json={"email": "weakpass@example.in", "full_name": "Weak Pass", "password": "onlyletters"},
    )
    assert weak_reg.status_code == 422

    # 4. Oversized payload Content-Length rejected with 413
    oversized = client.post(
        "/api/v1/auth/login",
        headers={"Content-Length": "99999999"},
        content=b"{}",
    )
    assert oversized.status_code == 413

    # 5. Refresh token accepted cleanly via JSON body + no-store header; access token rejected at /refresh
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "analyst@prophecy.ai", "password": "ProphecyAnalyst!2026"},
    )
    assert login.status_code == 200
    assert login.headers.get("Cache-Control") == "no-store"
    tokens = login.json()

    refreshed = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 200
    assert "access_token" in refreshed.json()

    bad_refresh = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["access_token"]})
    assert bad_refresh.status_code == 401


def test_phase9_ssrf_guard_and_log_secret_redaction():
    # Blocked internal/metadata/non-http schemes
    for bad_url in (
        "http://127.0.0.1:8000/secret",
        "http://169.254.169.254/latest/meta-data",
        "http://10.0.0.5/internal",
        "http://localhost:5432",
        "https://metadata.google.internal/computeMetadata",
        "file:///etc/passwd",
    ):
        with pytest.raises(ValueError):
            validate_external_url(bad_url)

    assert validate_external_url("https://api.data.gov.in/resource/test") == "https://api.data.gov.in/resource/test"

    # Log redaction scrubs JWT, Bearer, api_key, password, refresh_token
    noisy = (
        "Authorization: Bearer abcdef1234567890 "
        "jwt=eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ0ZXN0In0.signature123456 "
        "api_key=MY_SECRET_KEY_12345 password=TopSecret99 refresh_token=tok12345"
    )
    scrubbed = redact_secrets(noisy)
    assert "abcdef1234567890" not in scrubbed
    assert "signature123456" not in scrubbed
    assert "MY_SECRET_KEY_12345" not in scrubbed
    assert "TopSecret99" not in scrubbed
    assert "tok12345" not in scrubbed
