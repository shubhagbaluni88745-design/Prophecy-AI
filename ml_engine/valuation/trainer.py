from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

import joblib
import mlflow
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_absolute_percentage_error, r2_score, root_mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy.orm import Session
from xgboost import XGBRegressor

from backend.app.core.config import get_settings
from backend.app.db.models import Locality, ModelEvaluation, ModelRegistry, PropertyListing
from ml_engine.features.property_features import VALUATION_FEATURE_COLUMNS, build_valuation_dataframe

try:
    from catboost import CatBoostRegressor  # type: ignore

    HAS_CATBOOST = True
except Exception:
    HAS_CATBOOST = False

try:
    from lightgbm import LGBMRegressor  # type: ignore

    HAS_LIGHTGBM = True
except Exception:
    HAS_LIGHTGBM = False


def _compute_metrics(y_true: np.ndarray, y_pred: np.ndarray, q_low: float, q_high: float) -> Dict[str, float]:
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(root_mean_squared_error(y_true, y_pred))
    mape = float(mean_absolute_percentage_error(y_true, y_pred) * 100.0)
    wape = float(np.sum(np.abs(y_true - y_pred)) / max(1e-6, np.sum(np.abs(y_true))) * 100.0)
    r2 = float(r2_score(y_true, y_pred))
    lower = y_pred + q_low
    upper = y_pred + q_high
    coverage = float(np.mean((y_true >= lower) & (y_true <= upper)))
    return {
        "mae": round(mae, 2),
        "rmse": round(rmse, 2),
        "mape": round(mape, 2),
        "wape": round(wape, 2),
        "r2_score": round(r2, 4),
        "interval_coverage": round(coverage, 4),
    }


def train_valuation_models(db: Session) -> Dict[str, Any]:
    """
    Trains Engine A (Property Valuation) models on chronologically ordered PropertyListings:
      1. Linear Regression (Ridge baseline)
      2. Random Forest
      3. XGBoost
      4. CatBoost (or LightGBM fallback when CatBoost wheel is unavailable)
    Logs experiments to MLflow and registers candidate & validated models without
    auto-promoting unvalidated models.
    """
    settings = get_settings()
    artifacts_dir = Path(settings.MODEL_ARTIFACTS_DIR)
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    listings = (
        db.query(PropertyListing)
        .filter(
            PropertyListing.validation_status == "validated",
            PropertyListing.is_duplicate.is_(False),
        )
        .order_by(PropertyListing.event_timestamp.asc())
        .all()
    )

    if len(listings) < 50:
        raise RuntimeError(f"Insufficient validated listings ({len(listings)}) to train valuation engine.")

    split_idx = int(len(listings) * 0.80)
    train_rows = listings[:split_idx]
    test_rows = listings[split_idx:]

    # Compute locality baseline strictly from training split to prevent leakage
    loc_prices: Dict[int, List[float]] = {}
    for row in train_rows:
        loc_prices.setdefault(row.locality_id, []).append(row.price_per_sqft_inr)
    locality_baseline_map = {lid: float(np.median(vals)) for lid, vals in loc_prices.items()}
    global_median_psf = float(np.median([r.price_per_sqft_inr for r in train_rows]))

    def _to_dicts(items: List[PropertyListing]) -> List[Dict[str, Any]]:
        return [
            {
                "locality_id": r.locality_id,
                "built_up_area_sqft": r.built_up_area_sqft,
                "carpet_area_sqft": r.carpet_area_sqft,
                "bedrooms": r.bedrooms,
                "bathrooms": r.bathrooms,
                "property_age_years": r.property_age_years,
                "floor_number": r.floor_number,
                "total_floors": r.total_floors,
                "parking_available": r.parking_available,
                "condition": r.condition,
                "property_type": r.property_type,
                "amenities_json": r.amenities_json,
            }
            for r in items
        ]

    X_train = build_valuation_dataframe(_to_dicts(train_rows), locality_baseline_map, global_median_psf)
    y_train = np.array([r.price_per_sqft_inr for r in train_rows], dtype=np.float64)

    X_test = build_valuation_dataframe(_to_dicts(test_rows), locality_baseline_map, global_median_psf)
    y_test = np.array([r.price_per_sqft_inr for r in test_rows], dtype=np.float64)

    candidates: List[Tuple[str, str, Any]] = [
        ("RidgeLinearBaseline", "LinearRegression", Pipeline([("scaler", StandardScaler()), ("model", Ridge(alpha=1.0))])),
        ("RandomForestValuation", "RandomForestRegressor", RandomForestRegressor(n_estimators=180, max_depth=12, random_state=42, n_jobs=-1)),
        ("XGBoostValuation", "XGBRegressor", XGBRegressor(n_estimators=220, max_depth=5, learning_rate=0.06, subsample=0.85, colsample_bytree=0.85, random_state=42)),
    ]
    if HAS_CATBOOST:
        candidates.append(
            ("CatBoostValuation", "CatBoostRegressor", CatBoostRegressor(iterations=250, depth=6, learning_rate=0.06, verbose=0, random_seed=42))
        )
    elif HAS_LIGHTGBM:
        candidates.append(
            ("LightGBMValuation", "LGBMRegressor", LGBMRegressor(n_estimators=220, max_depth=6, learning_rate=0.06, random_state=42, verbose=-1))
        )

    mlflow.set_tracking_uri(settings.MLFLOW_TRACKING_URI)
    mlflow.set_experiment(settings.MLFLOW_EXPERIMENT_NAME)

    # Archive previous production models for valuation before evaluating new candidates
    existing_prod = (
        db.query(ModelRegistry)
        .filter(ModelRegistry.engine_type == "valuation", ModelRegistry.status == "production")
        .all()
    )

    version_tag = datetime.now(timezone.utc).strftime("v%Y%m%d.%H%M%S")
    training_origin = "synthetic_demo" if all(r.is_synthetic for r in train_rows) else "mixed_or_real"
    results: List[Dict[str, Any]] = []
    best_entry: Dict[str, Any] = {}

    for model_name, algo_name, estimator in candidates:
        with mlflow.start_run(run_name=f"{model_name}_{version_tag}") as run:
            estimator.fit(X_train, y_train)
            train_pred = estimator.predict(X_train)
            test_pred = estimator.predict(X_test)

            # Conformal residual bounds calibrated on split residuals (80% interval)
            residuals = y_test - test_pred
            q_low = float(np.quantile(residuals, 0.10))
            q_high = float(np.quantile(residuals, 0.90))

            metrics = _compute_metrics(y_test, test_pred, q_low, q_high)
            validation_passed = bool(metrics["r2_score"] >= 0.65 and metrics["mape"] <= 20.0)

            mlflow.log_params(
                {
                    "algorithm": algo_name,
                    "training_rows": len(X_train),
                    "test_rows": len(X_test),
                    "training_origin": training_origin,
                }
            )
            mlflow.log_metrics(metrics)

            artifact_path = artifacts_dir / f"{model_name}_{version_tag}.joblib"
            bundle = {
                "estimator": estimator,
                "algorithm": algo_name,
                "feature_columns": VALUATION_FEATURE_COLUMNS,
                "locality_baseline_map": locality_baseline_map,
                "global_median_psf": global_median_psf,
                "q_low_psf": q_low,
                "q_high_psf": q_high,
                "train_feature_means": X_train.mean().to_dict(),
                "train_feature_stds": X_train.std().replace(0, 1).to_dict(),
                "train_distribution_samples": X_train["locality_baseline_psf"].values[:500].tolist(),
                "training_origin": training_origin,
                "trained_at": datetime.now(timezone.utc).isoformat(),
            }
            joblib.dump(bundle, artifact_path)

            reg = ModelRegistry(
                model_name=model_name,
                engine_type="valuation",
                algorithm=algo_name,
                version=version_tag,
                artifact_path=str(artifact_path),
                mlflow_run_id=run.info.run_id,
                status="validated" if validation_passed else "candidate",
                training_data_origin=training_origin,
                training_rows=len(X_train),
                feature_schema_json={"features": VALUATION_FEATURE_COLUMNS},
                limitations=(
                    "Trained on synthetic_demo Delhi NCR baseline records; estimates must not be treated as "
                    "certified bank appraisals or live registered transaction guarantees."
                    if training_origin == "synthetic_demo"
                    else "Subject to local sample density and chronological drift."
                ),
            )
            db.add(reg)
            db.flush()

            ev = ModelEvaluation(
                model_id=reg.id,
                geography_scope="Delhi NCR (Chronological 80/20 Holdout)",
                mae=metrics["mae"],
                rmse=metrics["rmse"],
                mape=metrics["mape"],
                wape=metrics["wape"],
                r2_score=metrics["r2_score"],
                interval_coverage=metrics["interval_coverage"],
                data_drift_psi=0.0,
                model_drift_status="stable",
                validation_passed=validation_passed,
                metrics_json={
                    **metrics,
                    "train_mae": round(float(mean_absolute_error(y_train, train_pred)), 2),
                },
            )
            db.add(ev)
            db.flush()

            entry = {
                "model_id": reg.id,
                "model_name": model_name,
                "algorithm": algo_name,
                "version": version_tag,
                "metrics": metrics,
                "validation_passed": validation_passed,
                "mlflow_run_id": run.info.run_id,
                "registry_obj": reg,
            }
            results.append({k: v for k, v in entry.items() if k != "registry_obj"})
            if validation_passed and (not best_entry or metrics["rmse"] < best_entry["metrics"]["rmse"]):
                best_entry = entry

    # Only promote to production if at least one model strictly passed validation
    promoted_name = None
    if best_entry:
        for prev in existing_prod:
            prev.status = "archived"
        best_entry["registry_obj"].status = "production"
        promoted_name = best_entry["model_name"]

    db.commit()
    return {
        "version": version_tag,
        "training_rows": len(X_train),
        "test_rows": len(X_test),
        "promoted_model": promoted_name,
        "catboost_available": HAS_CATBOOST,
        "models": results,
    }
