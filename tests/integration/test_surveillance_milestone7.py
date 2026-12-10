from fastapi.testclient import TestClient

from backend.app.db.models import Alert, AuditLog, City, ModelEvaluation, ModelRegistry, Notification
from backend.app.db.session import SessionLocal
from monitoring.worker import evaluate_alert_rules


def _login_headers(client: TestClient, email: str, password: str) -> dict:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_surveillance_multi_detector_scan_validation_and_audit_workflow(client: TestClient):
    analyst_headers = _login_headers(client, "analyst@prophecy.ai", "ProphecyAnalyst!2026")
    reg_v = client.post(
        "/api/v1/auth/register",
        json={"email": "surv_viewer@example.in", "full_name": "Surv Viewer", "password": "Password!2026"},
    )
    assert reg_v.status_code in {200, 201}
    viewer_headers = {"Authorization": f"Bearer {reg_v.json()['access_token']}"}

    scan_res = client.post("/api/v1/system/anomaly-scan", headers=analyst_headers)
    assert scan_res.status_code == 200
    scan_data = scan_res.json()
    assert scan_data["total_detected"] >= 5
    assert "DBSCANSpatialCluster" in scan_data["detectors_executed"]
    assert "AskingRegisteredSpreadChecker" in scan_data["detectors_executed"]
    assert scan_data["validation"]["validation_available"] is True
    assert 0.0 <= scan_data["validation"]["precision"] <= 1.0
    assert 0.0 <= scan_data["validation"]["recall"] <= 1.0
    assert 0.0 <= scan_data["validation"]["false_positive_rate"] <= 1.0

    # Verify Engine C benchmark persisted into ModelRegistry & ModelEvaluation
    with SessionLocal() as db:
        reg = db.query(ModelRegistry).filter(ModelRegistry.model_name == "Prophecy-Anomaly-Surveillance-v1").first()
        assert reg is not None
        ev = db.query(ModelEvaluation).filter(ModelEvaluation.model_id == reg.id).first()
        assert ev is not None
        assert "precision" in ev.metrics_json

    # List anomalies & check timeline + synthetic origin tracking
    anom_res = client.get("/api/v1/surveillance/anomalies")
    assert anom_res.status_code == 200
    anom_body = anom_res.json()
    assert anom_body["total"] >= 1
    assert isinstance(anom_body["timeline"], list) and len(anom_body["timeline"]) >= 1
    assert anom_body["summary"]["synthetic_count"] >= 1
    first_id = anom_body["items"][0]["id"]

    # Viewer cannot acknowledge/update anomaly status (RBAC 403), unauthenticated gets 401
    assert client.patch(f"/api/v1/surveillance/anomalies/{first_id}", json={"status": "reviewed"}).status_code == 401
    assert (
        client.patch(
            f"/api/v1/surveillance/anomalies/{first_id}",
            json={"status": "reviewed"},
            headers=viewer_headers,
        ).status_code
        == 403
    )

    # Analyst can acknowledge anomaly cleanly + AuditLog recorded
    upd = client.patch(
        f"/api/v1/surveillance/anomalies/{first_id}",
        json={"status": "reviewed"},
        headers=analyst_headers,
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "reviewed"
    assert upd.json()["audit_logged"] is True

    with SessionLocal() as db:
        log = (
            db.query(AuditLog)
            .filter(AuditLog.resource == f"/surveillance/anomalies/{first_id}")
            .first()
        )
        assert log is not None


def test_surveillance_intelligence_infra_and_ai_tool(client: TestClient):
    geo = client.get("/api/v1/market/states").json()
    noida = next(c for c in geo["cities"] if c["name"] == "Noida")
    kochi = next(c for c in geo["cities"] if c["name"] == "Kochi")
    mumbai = next(c for c in geo["cities"] if c["name"] == "Mumbai")

    # Noida intelligence returns trend classifications, neighbours, infra with non-causal notice
    noida_res = client.get(f"/api/v1/surveillance/intelligence?city_id={noida['id']}")
    assert noida_res.status_code == 200
    nb = noida_res.json()
    assert nb["available"] is True
    assert nb["has_sufficient_trend_history"] is True
    assert any(t["classification"] != "insufficient_data" for t in nb["locality_trends"])
    assert len(nb["infrastructure_intelligence"]) >= 1
    assert "causation" in nb["non_causation_disclosure"].lower()
    assert nb["detector_validation"]["validation_available"] is True

    # Mumbai (8 months) / Kochi (0 months) report honest insufficient_data / unavailable
    mumbai_res = client.get(f"/api/v1/surveillance/intelligence?city_id={mumbai['id']}")
    assert mumbai_res.status_code == 200
    assert mumbai_res.json()["locality_trends"] or mumbai_res.json()["has_sufficient_trend_history"] is False

    kochi_res = client.get(f"/api/v1/surveillance/intelligence?city_id={kochi['id']}")
    assert kochi_res.status_code == 200
    assert kochi_res.json()["has_sufficient_trend_history"] is False
    # City with neither price history nor MoHUA metro reference remains completely unavailable
    vizag = next(c for c in geo["cities"] if c["name"] == "Visakhapatnam")
    vizag_res = client.get(f"/api/v1/surveillance/intelligence?city_id={vizag['id']}")
    assert vizag_res.status_code == 200
    assert vizag_res.json()["available"] is False
    assert vizag_res.json()["has_sufficient_trend_history"] is False

    # AI Research Assistant invokes analyze_market_surveillance cleanly
    ai_res = client.post(
        "/api/v1/agent/query",
        json={"query": "What anomalies and emerging trends are flagged in Noida?"},
    )
    assert ai_res.status_code == 200
    ab = ai_res.json()
    assert ab["intent"] == "market_surveillance_and_intelligence"
    assert any(t["tool_name"] == "analyze_market_surveillance" for t in ab["tools_executed"])
    assert any("causation" in lim.lower() for lim in ab["limitations"])


def test_synthetic_alert_notifications_explicitly_labeled():
    with SessionLocal() as db:
        noida = db.query(City).filter(City.name == "Noida").first()
        assert noida is not None
        alert = Alert(
            city_id=noida.id,
            name="M7 Demo Surge Watch",
            alert_type="price_movement",
            condition_metric="median_price_sqft_inr",
            condition_operator=">",
            threshold_value=100.0,
            is_active=True,
        )
        db.add(alert)
        db.commit()
        db.refresh(alert)

        created = evaluate_alert_rules(db)
        assert created >= 1
        notif = db.query(Notification).filter(Notification.alert_id == alert.id).first()
        assert notif is not None
        assert notif.title.startswith("[DEMO SIGNAL]")
        assert notif.metadata_json.get("is_synthetic") is True
