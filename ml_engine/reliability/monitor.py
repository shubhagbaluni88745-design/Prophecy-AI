from pathlib import Path
from typing import Any, Dict, List

import joblib
import numpy as np
from sqlalchemy.orm import Session

from backend.app.db.models import Locality, ModelEvaluation, ModelRegistry, PropertyListing


def compute_psi(expected: np.ndarray, actual: np.ndarray, bins: int = 10) -> float:
    """Population Stability Index (PSI) for feature/target drift monitoring."""
    if len(expected) < 10 or len(actual) < 10:
        return 0.0
    quantiles = np.linspace(0, 1, bins + 1)
    edges = np.unique(np.quantile(expected, quantiles))
    if len(edges) < 3:
        return 0.0
    exp_counts, _ = np.histogram(expected, bins=edges)
    act_counts, _ = np.histogram(actual, bins=edges)
    exp_pct = np.clip(exp_counts / max(1, len(expected)), 1e-4, 1.0)
    act_pct = np.clip(act_counts / max(1, len(actual)), 1e-4, 1.0)
    psi = float(np.sum((act_pct - exp_pct) * np.log(act_pct / exp_pct)))
    return round(max(0.0, psi), 4)


def evaluate_model_drift_and_health(db: Session) -> Dict[str, Any]:
    models = db.query(ModelRegistry).order_by(ModelRegistry.trained_at.desc()).all()
    recent_listings = (
        db.query(PropertyListing)
        .filter(PropertyListing.validation_status == "validated")
        .order_by(PropertyListing.event_timestamp.desc())
        .limit(200)
        .all()
    )
    loc_medians = {
        l.id: float(l.median_price_sqft_inr or 11000.0) for l in db.query(Locality).all()
    }
    actual_dist = np.array([loc_medians.get(r.locality_id, 11000.0) for r in recent_listings], dtype=np.float64)

    summary_models: List[Dict[str, Any]] = []
    for m in models:
        latest_eval = (
            db.query(ModelEvaluation)
            .filter(ModelEvaluation.model_id == m.id)
            .order_by(ModelEvaluation.evaluated_at.desc())
            .first()
        )
        psi = latest_eval.data_drift_psi if latest_eval else 0.0
        drift_status = latest_eval.model_drift_status if latest_eval else "unknown"

        if m.engine_type == "valuation" and m.artifact_path and Path(m.artifact_path).exists():
            try:
                bundle = joblib.load(m.artifact_path)
                train_samples = np.array(bundle.get("train_distribution_samples", []), dtype=np.float64)
                if len(train_samples) >= 10 and len(actual_dist) >= 10:
                    psi = compute_psi(train_samples, actual_dist)
                    drift_status = "stable" if psi < 0.10 else ("moderate_shift" if psi < 0.25 else "drift_detected")
                    if latest_eval:
                        latest_eval.data_drift_psi = psi
                        latest_eval.model_drift_status = drift_status
            except Exception:
                pass

        summary_models.append(
            {
                "id": m.id,
                "model_name": m.model_name,
                "engine_type": m.engine_type,
                "algorithm": m.algorithm,
                "version": m.version,
                "status": m.status,
                "training_data_origin": m.training_data_origin,
                "training_rows": m.training_rows,
                "trained_at": m.trained_at.isoformat(),
                "mlflow_run_id": m.mlflow_run_id,
                "limitations": m.limitations,
                "evaluation": {
                    "geography_scope": latest_eval.geography_scope if latest_eval else None,
                    "mae": latest_eval.mae if latest_eval else None,
                    "rmse": latest_eval.rmse if latest_eval else None,
                    "mape": latest_eval.mape if latest_eval else None,
                    "wape": latest_eval.wape if latest_eval else None,
                    "r2_score": latest_eval.r2_score if latest_eval else None,
                    "directional_accuracy": latest_eval.directional_accuracy if latest_eval else None,
                    "interval_coverage": latest_eval.interval_coverage if latest_eval else None,
                    "data_drift_psi": psi,
                    "model_drift_status": drift_status,
                    "validation_passed": latest_eval.validation_passed if latest_eval else False,
                },
            }
        )

    db.commit()
    return {
        "total_registered_models": len(summary_models),
        "production_models": [m for m in summary_models if m["status"] == "production"],
        "models": summary_models,
    }
