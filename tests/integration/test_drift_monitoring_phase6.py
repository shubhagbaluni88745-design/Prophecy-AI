"""Integration tests for Phase 6 — Model Drift Monitoring, Alerts & Retraining Guardrails."""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from backend.app.db.models import Anomaly, ModelRegistry, Notification, Prediction, PredictionEvaluation
from backend.app.db.session import SessionLocal
from ml_engine.reliability.drift import evaluate_comprehensive_model_drift, run_drift_alert_scan


def _login(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return resp.json()["access_token"]


def test_phase6_model_drift_endpoint_separates_pilllars_and_gates_sparse_scopes(client: TestClient):
    res = client.get("/api/v1/system/model-drift")
    assert res.status_code == 200
    body = res.json()

    assert body["monitored_model"] is not None
    assert body["provenance_and_freshness"]["is_synthetic_demo"] is True
    assert body["retraining_recommendation"]["auto_retrain_executed"] is False
    assert body["retraining_recommendation"]["auto_promotion_allowed"] is False

    # Input data drift on NCR pilot listings must evaluate cleanly
    inp = body["input_data_drift"]
    assert inp["data_sufficiency"] == "sufficient"
    assert inp["reference_period"] is not None
    assert inp["current_period"] is not None
    assert len(inp["numerical_features"]) >= 4

    # Without actual post-prediction outcomes logged, performance drift must report unavailable (never holdout!)
    perf = body["model_performance_drift"]
    assert perf["status"] == "unavailable"
    assert perf["current_metrics"] is None

    # Sparse commercial segment must report insufficient_data cleanly
    comm = client.get("/api/v1/system/model-drift?property_segment=commercial")
    assert comm.status_code == 200
    assert comm.json()["input_data_drift"]["data_sufficiency"] == "insufficient_data"


def test_phase6_prediction_and_performance_drift_alerts_dedup_and_ack(client: TestClient):
    created_pred_ids = []
    created_eval_ids = []
    try:
        with SessionLocal() as db:
            prod = (
                db.query(ModelRegistry)
                .filter(ModelRegistry.engine_type == "valuation", ModelRegistry.status == "production")
                .first()
            )
            assert prod is not None
            base_time = datetime.now(timezone.utc) - timedelta(days=30)

            # Inject 12 reference predictions (~9,000) & 12 drifted current predictions (~18,500) + outcomes
            for i in range(24):
                is_cur = i >= 12
                pred_val = 18500.0 if is_cur else 9000.0
                actual_val = 23500.0 if is_cur else 9200.0
                abs_err = abs(actual_val - pred_val)
                pr = Prediction(
                    model_id=prod.id,
                    prediction_type="valuation",
                    predicted_value=pred_val,
                    lower_bound=pred_val - 1200.0,
                    upper_bound=pred_val + 1200.0,
                    confidence_level=0.80,
                    data_sufficiency_status="sufficient",
                    is_simulated=True,
                    created_at=base_time + timedelta(days=i),
                )
                db.add(pr)
                db.flush()
                created_pred_ids.append(pr.id)

                if is_cur and i < 18:
                    pe = PredictionEvaluation(
                        prediction_id=pr.id,
                        actual_value=actual_val,
                        absolute_error=abs_err,
                        percentage_error=round(abs_err / actual_val * 100.0, 2),
                        within_interval=(pr.lower_bound <= actual_val <= pr.upper_bound),
                        evaluated_at=base_time + timedelta(days=i + 1),
                    )
                    db.add(pe)
                    db.flush()
                    created_eval_ids.append(pe.id)

            db.commit()

            drift_report = evaluate_comprehensive_model_drift(db, model_id=prod.id)
            assert drift_report["prediction_drift"]["status"] == "critical"
            assert drift_report["prediction_drift"]["psi"] >= 0.25
            assert drift_report["model_performance_drift"]["status"] == "critical"
            assert drift_report["model_performance_drift"]["evaluation_sample_size"] == 6
            assert drift_report["retraining_recommendation"]["recommended"] is True
            assert drift_report["retraining_recommendation"]["auto_retrain_executed"] is False

        # RBAC check on drift scan & alert ack
        unauth_scan = client.post("/api/v1/system/drift-scan")
        assert unauth_scan.status_code == 401

        analyst_tok = _login(client, "analyst@prophecy.ai", "ProphecyAnalyst!2026")
        headers = {"Authorization": f"Bearer {analyst_tok}"}

        scan1 = client.post("/api/v1/system/drift-scan", headers=headers)
        assert scan1.status_code == 200
        assert scan1.json()["alerts_created"] >= 2

        # Immediate second scan must deduplicate open alerts rather than spamming duplicates
        scan2 = client.post("/api/v1/system/drift-scan", headers=headers)
        assert scan2.status_code == 200
        assert scan2.json()["alerts_created"] == 0
        assert scan2.json()["alerts_deduplicated"] >= 2

        # Acknowledge alert cleanly
        drift_view = client.get("/api/v1/system/model-drift").json()
        open_alerts = [a for a in drift_view["drift_alerts"] if a["status"] == "open"]
        assert len(open_alerts) >= 2
        ack = client.patch(
            f"/api/v1/system/drift-alerts/{open_alerts[0]['id']}",
            headers=headers,
            json={"status": "reviewed"},
        )
        assert ack.status_code == 200
        assert ack.json()["status"] == "reviewed"
    finally:
        # Clean up test mutations so session DB stays clean for downstream tests
        with SessionLocal() as db:
            if created_eval_ids:
                db.query(PredictionEvaluation).filter(PredictionEvaluation.id.in_(created_eval_ids)).delete(synchronize_session=False)
            if created_pred_ids:
                db.query(Prediction).filter(Prediction.id.in_(created_pred_ids)).delete(synchronize_session=False)
            db.query(Anomaly).filter(Anomaly.entity_type == "model_drift").delete(synchronize_session=False)
            db.query(Notification).filter(Notification.title.like("Model Drift Alert%")).delete(synchronize_session=False)
            db.commit()
