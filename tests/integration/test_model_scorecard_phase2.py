from fastapi.testclient import TestClient

from backend.app.db.models import ModelRegistry
from backend.app.db.session import SessionLocal
from ml_engine.reliability.monitor import _derive_operational_state


def test_phase2_model_scorecard_covers_engines_cities_and_trust_link(client: TestClient):
    # Ensure a forecasting evaluation is also recorded alongside valuation & anomaly models
    geo = client.get("/api/v1/market/states").json()
    noida = next(c for c in geo["cities"] if c["name"] == "Noida")
    fc_res = client.get(f"/api/v1/market/forecast?city_id={noida['id']}&horizon_months=12")
    assert fc_res.status_code == 200
    assert fc_res.json()["forecast_status"] == "available"

    res = client.get("/api/v1/system/model-health")
    assert res.status_code == 200
    body = res.json()

    engines = {m["engine_type"] for m in body["models"]}
    assert {"valuation", "forecasting", "anomaly"}.issubset(engines)

    # All synthetic pilot models must honestly carry demonstration-only status (never live "trained")
    assert body["state_counts"]["trained"] == 0
    assert body["state_counts"]["demonstration_only"] >= 5

    # Production valuation model includes train vs out-of-sample, city & segment metrics, history
    prod = body["production_models"][0]
    assert prod["operational_state"] == "demonstration-only"
    assert prod["artifact_verified"] is True
    assert prod["training_period"] is not None
    assert prod["evaluation"]["train_mae"] is not None
    assert prod["evaluation"]["mae"] is not None
    assert prod["evaluation"]["rmse"] is not None
    assert prod["evaluation"]["mape"] is not None
    assert len(prod["city_performance"]) >= 3
    assert len(prod["segment_performance"]) >= 1
    assert len(prod["evaluation_history"]) >= 1

    # Forecasting model exposes rolling-origin WAPE / directional accuracy history
    fc_model = next(m for m in body["models"] if m["engine_type"] == "forecasting")
    assert fc_model["evaluation"]["wape"] is not None
    assert fc_model["evaluation"]["directional_accuracy"] is not None
    assert len(fc_model["evaluation_history"]) >= 1

    # Anomaly model exposes benchmark precision/recall/FPR
    anom_model = next(m for m in body["models"] if m["engine_type"] == "anomaly")
    assert anom_model["evaluation"]["precision"] is not None
    assert anom_model["evaluation"]["false_positive_rate"] is not None

    # National city coverage matrix
    assert len(body["city_model_coverage"]) == 89
    cov_map = {c["city_name"]: c for c in body["city_model_coverage"]}
    for ncr in ("Delhi", "Noida", "Greater Noida", "Ghaziabad", "Gurugram"):
        assert cov_map[ncr]["valuation_status"] == "demonstration-only"
        assert cov_map[ncr]["forecasting_status"] == "demonstration-only"
        assert cov_map[ncr]["surveillance_status"] == "demonstration-only"

    # Mumbai, Pune, Bengaluru have synthetic partial history only -> NEVER classified as "trained"
    for partial_city in ("Mumbai", "Pune", "Bengaluru"):
        assert cov_map[partial_city]["valuation_status"] == "unavailable"
        assert cov_map[partial_city]["forecasting_status"] == "unavailable"
        assert cov_map[partial_city]["surveillance_status"] == "unvalidated"
        assert cov_map[partial_city]["surveillance_status"] != "trained"

    assert cov_map["Kochi"]["valuation_status"] == "unavailable"
    assert cov_map["Kochi"]["surveillance_status"] == "unavailable"

    # No city in the entire 89-city registry may ever report "trained" when zero verified streams exist
    assert all(
        c["valuation_status"] != "trained"
        and c["forecasting_status"] != "trained"
        and c["surveillance_status"] != "trained"
        for c in body["city_model_coverage"]
    )

    # Even if an Engine C anomaly record is queried without any registered anomaly model, status stays unvalidated (never trained)
    with SessionLocal() as db:
        from ml_engine.reliability.monitor import evaluate_model_drift_and_health

        db.query(ModelRegistry).filter(ModelRegistry.engine_type == "anomaly").delete()
        db.commit()
        no_anom = evaluate_model_drift_and_health(db)
        no_anom_map = {c["city_name"]: c for c in no_anom["city_model_coverage"]}
        assert no_anom_map["Noida"]["surveillance_status"] == "unvalidated"
        assert no_anom_map["Mumbai"]["surveillance_status"] == "unvalidated"
        # Restore Engine C registration via normal detector scan so downstream tests see baseline state
        from ml_engine.anomaly.detector import run_anomaly_detection

        run_anomaly_detection(db)

    # Phase 1 Data Trust Link
    trust = body["data_trust_link"]
    assert 0.0 <= trust["overall_data_trust_score"] <= 100.0
    assert trust["verified_official_sources"] == 0

    # Engine type query filter
    val_only = client.get("/api/v1/system/model-health?engine_type=valuation").json()
    assert all(m["engine_type"] == "valuation" for m in val_only["models"])


def test_phase2_untrained_model_is_never_marked_operational():
    dummy = ModelRegistry(
        model_name="UntrainedTestModel",
        engine_type="valuation",
        algorithm="Ridge",
        version="v0.0.1",
        artifact_path="nonexistent/artifact.joblib",
        status="candidate",
        training_data_origin="synthetic_demo",
        training_rows=0,
    )
    assert _derive_operational_state(dummy, [], artifact_ok=False) == "untrained"

    # Missing artifact on disk must still report untrained even if DB rows existed
    with SessionLocal() as db:
        prod = db.query(ModelRegistry).filter(ModelRegistry.engine_type == "valuation", ModelRegistry.status == "production").first()
        assert prod is not None
        assert _derive_operational_state(prod, list(prod.evaluations), artifact_ok=False) == "untrained"
