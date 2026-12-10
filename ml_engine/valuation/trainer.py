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
from backend.app.db.models import City, Locality, ModelEvaluation, ModelRegistry, PropertyListing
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


MIN_CITY_TRAIN_ROWS = 30
MIN_TYPE_TRAIN_ROWS = 20


def _compute_metrics(y_true: np.ndarray, y_pred: np.ndarray, q_low: float, q_high: float) -> Dict[str, float]:
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(root_mean_squared_error(y_true, y_pred))
    mape = float(mean_absolute_percentage_error(y_true, y_pred) * 100.0)
    wape = float(np.sum(np.abs(y_true - y_pred)) / max(1e-6, np.sum(np.abs(y_true))) * 100.0)
    r2 = float(r2_score(y_true, y_pred)) if len(y_true) >= 2 else 0.0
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


def _group_holdout_metrics(
    keys: List[str],
    y_true: np.ndarray,
    y_pred: np.ndarray,
    q_low: float,
    q_high: float,
    min_samples: int = 5,
) -> Dict[str, Dict[str, Any]]:
    grouped: Dict[str, List[int]] = {}
    for idx, k in enumerate(keys):
        grouped.setdefault(k, []).append(idx)

    out: Dict[str, Dict[str, Any]] = {}
    for k, indices in grouped.items():
        if len(indices) < min_samples:
            continue
        yt = y_true[indices]
        yp = y_pred[indices]
        m = _compute_metrics(yt, yp, q_low, q_high)
        m["sample_count"] = len(indices)
        out[k] = m
    return out


def train_valuation_models(db: Session) -> Dict[str, Any]:
    """
    Trains Engine A (Property Valuation) models on chronologically ordered PropertyListings:
      1. Linear Regression (Ridge baseline)
      2. Random Forest
      3. XGBoost
      4. CatBoost (or LightGBM fallback when CatBoost wheel is unavailable)
    Computes chronological holdout metrics overall, per city, and per property type/segment.
    Logs experiments to MLflow and registers candidate & validated models without
    auto-promoting unvalidated models.
    """
    settings = get_settings()
    artifacts_dir = Path(settings.MODEL_ARTIFACTS_DIR)
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    rows = (
        db.query(PropertyListing, Locality, City)
        .join(Locality, PropertyListing.locality_id == Locality.id)
        .join(City, Locality.city_id == City.id)
        .filter(
            PropertyListing.validation_status == "validated",
            PropertyListing.is_duplicate.is_(False),
        )
        .order_by(PropertyListing.event_timestamp.asc())
        .all()
    )

    if len(rows) < 50:
        raise RuntimeError(f"Insufficient validated listings ({len(rows)}) to train valuation engine.")

    split_idx = int(len(rows) * 0.80)
    train_tuples = rows[:split_idx]
    test_tuples = rows[split_idx:]

    train_rows = [r[0] for r in train_tuples]
    test_rows = [r[0] for r in test_tuples]

    # Track modeled cities, property types, segments, sources, and observation dates strictly from train split
    city_train_counts: Dict[int, int] = {}
    type_train_counts: Dict[str, int] = {}
    seg_train_counts: Dict[str, int] = {}
    source_ids = set()

    for lst, loc, _city in train_tuples:
        city_train_counts[loc.city_id] = city_train_counts.get(loc.city_id, 0) + 1
        type_train_counts[lst.property_type] = type_train_counts.get(lst.property_type, 0) + 1
        seg_train_counts[lst.property_segment] = seg_train_counts.get(lst.property_segment, 0) + 1
        source_ids.add(lst.source_id)

    trained_city_ids = sorted(cid for cid, cnt in city_train_counts.items() if cnt >= MIN_CITY_TRAIN_ROWS)
    supported_property_types = sorted(pt for pt, cnt in type_train_counts.items() if cnt >= MIN_TYPE_TRAIN_ROWS)
    supported_property_segments = sorted(seg for seg, cnt in seg_train_counts.items() if cnt >= MIN_TYPE_TRAIN_ROWS)

    obs_min_date = train_rows[0].event_timestamp.date().isoformat()
    obs_max_date = test_rows[-1].event_timestamp.date().isoformat()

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

    test_city_names = [c.name for _, _, c in test_tuples]
    test_prop_types = [f"{r.property_segment}:{r.property_type}" for r in test_rows]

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

    existing_prod = (
        db.query(ModelRegistry)
        .filter(ModelRegistry.engine_type == "valuation", ModelRegistry.status == "production")
        .all()
    )

    version_tag = datetime.now(timezone.utc).strftime("v%Y%m%d.%H%M%S")
    training_origin = "synthetic_demo" if all(r.is_synthetic for r in train_rows) else "mixed_or_real"
    results: List[Dict[str, Any]] = []
    best_entry: Dict[str, Any] = {}
    baseline_rmse: float = float("inf")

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
            by_city = _group_holdout_metrics(test_city_names, y_test, test_pred, q_low, q_high, min_samples=5)
            by_type = _group_holdout_metrics(test_prop_types, y_test, test_pred, q_low, q_high, min_samples=5)

            if model_name == "RidgeLinearBaseline":
                baseline_rmse = metrics["rmse"]

            validation_passed = bool(
                metrics["r2_score"] >= 0.65
                and metrics["mape"] <= 20.0
                and metrics["rmse"] <= baseline_rmse * 1.15
            )

            mlflow.log_params(
                {
                    "algorithm": algo_name,
                    "training_rows": len(X_train),
                    "test_rows": len(X_test),
                    "training_origin": training_origin,
                    "trained_cities": len(trained_city_ids),
                    "supported_property_types": ",".join(supported_property_types),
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
                "trained_city_ids": trained_city_ids,
                "supported_property_types": supported_property_types,
                "supported_property_segments": supported_property_segments,
                "observation_date_range": {"min_date": obs_min_date, "max_date": obs_max_date},
                "source_ids": sorted(source_ids),
                "by_city_metrics": by_city,
                "by_property_type_metrics": by_type,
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
                feature_schema_json={
                    "features": VALUATION_FEATURE_COLUMNS,
                    "trained_city_ids": trained_city_ids,
                    "supported_property_types": supported_property_types,
                    "supported_property_segments": supported_property_segments,
                    "observation_date_range": {"min_date": obs_min_date, "max_date": obs_max_date},
                },
                limitations=(
                    "Trained on synthetic_demo Delhi NCR baseline records; estimates must not be treated as "
                    "certified bank appraisals, guaranteed sale prices, or transferable to unmodeled cities."
                    if training_origin == "synthetic_demo"
                    else "Valid only within modeled cities and supported property segments; subject to drift."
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
                    "baseline_rmse": baseline_rmse,
                    "by_city": by_city,
                    "by_property_type": by_type,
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
                "by_city": by_city,
                "by_property_type": by_type,
                "validation_passed": validation_passed,
                "mlflow_run_id": run.info.run_id,
                "registry_obj": reg,
            }
            results.append({k: v for k, v in entry.items() if k != "registry_obj"})
            if validation_passed and (not best_entry or metrics["rmse"] < best_entry["metrics"]["rmse"]):
                best_entry = entry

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
        "trained_city_ids": trained_city_ids,
        "supported_property_types": supported_property_types,
        "promoted_model": promoted_name,
        "catboost_available": HAS_CATBOOST,
        "models": results,
    }
