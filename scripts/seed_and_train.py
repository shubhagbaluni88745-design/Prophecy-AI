import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.db.base import Base
from backend.app.db.models import ModelRegistry
from backend.app.db.session import SessionLocal, engine
from data_engine.pipeline.demo_generator import seed_geography_and_sources, seed_synthetic_demo_data
from ml_engine.anomaly.detector import run_anomaly_detection
from ml_engine.reliability.monitor import evaluate_model_drift_and_health
from ml_engine.valuation.trainer import train_valuation_models
from monitoring.worker import evaluate_alert_rules


def main():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        geo_summary = seed_geography_and_sources(db)
        print("Geography & sources seeded:", geo_summary)

        demo_summary = seed_synthetic_demo_data(db)
        print("Synthetic demo seed summary:", demo_summary)

        existing_prod = (
            db.query(ModelRegistry)
            .filter(ModelRegistry.engine_type == "valuation", ModelRegistry.status == "production")
            .first()
        )
        if not existing_prod:
            train_res = train_valuation_models(db)
            print("Valuation ML training summary:", train_res)
        else:
            print("Existing production valuation model found:", existing_prod.model_name, existing_prod.version)

        anom_res = run_anomaly_detection(db)
        print("Anomaly scan summary:", anom_res)

        alerts_fired = evaluate_alert_rules(db)
        print("Initial alerts evaluated, notifications created:", alerts_fired)

        drift = evaluate_model_drift_and_health(db)
        print("Registered models:", drift["total_registered_models"])


if __name__ == "__main__":
    main()
