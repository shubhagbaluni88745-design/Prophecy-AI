from pathlib import Path
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app.core.config import resolve_artifact_path
from backend.app.db.models import (
    Anomaly,
    City,
    Locality,
    MarketObservation,
    ModelEvaluation,
    ModelRegistry,
    PropertyListing,
    State,
)
from data_engine.pipeline.trust_report import compute_data_trust_and_provenance_report

try:
    from catboost import CatBoostRegressor  # noqa: F401

    HAS_CATBOOST = True
except Exception:
    HAS_CATBOOST = False


VALIDATION_METHODOLOGY_MAP = {
    "valuation": (
        "Chronological 80/20 Train/Holdout Split; locality price baselines learned strictly on train split "
        "to prevent leakage; stratified city & property-type holdouts with 80% conformal residual bounds."
    ),
    "forecasting": (
        "Chronological Rolling-Origin Out-of-Sample Backtesting (no future leakage) benchmarked against "
        "NaiveDriftBaseline with empirical horizon-scaled 80% residual bounds."
    ),
    "anomaly": (
        "Multi-detector cohort evaluation (IsolationForest, Robust MAD Z-Score, DBSCAN spatial clustering, "
        "QoQ change-point, spread & freshness checks) scored against structural defect cohorts + PSI shift."
    ),
}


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


def _derive_operational_state(
    model: ModelRegistry,
    eval_rows: List[ModelEvaluation],
    artifact_ok: bool,
) -> str:
    """
    Deterministic Phase 2 status indicator:
      - untrained: zero evaluations or missing trained artifact when file-backed
      - unavailable: archived or failed validation gate
      - demonstration-only: validated on synthetic_demo / synthetic_baseline
      - trained: validated on verified non-synthetic data
    """
    if not eval_rows:
        return "untrained"
    if model.engine_type == "valuation" and not artifact_ok:
        return "untrained"
    if model.status == "archived":
        return "unavailable"
    latest = eval_rows[0]
    if not latest.validation_passed and model.status not in {"production", "validated"}:
        return "unavailable"
    if model.training_data_origin in {"synthetic_demo", "synthetic_baseline"}:
        return "demonstration-only"
    return "trained"


def evaluate_model_drift_and_health(
    db: Session,
    engine_type_filter: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Phase 2 unified Engine D Model Reliability Scorecard.
    Never manufactures accuracy scores, never auto-retrains, and distinguishes
    trained vs demonstration-only vs untrained vs unavailable states cleanly.
    """
    models_q = db.query(ModelRegistry).order_by(ModelRegistry.trained_at.desc(), ModelRegistry.id.desc())
    if engine_type_filter:
        models_q = models_q.filter(ModelRegistry.engine_type == engine_type_filter)
    models = models_q.all()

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
    prod_bundle_city_ids: set[int] = set()
    prod_city_metrics: Dict[str, Any] = {}
    prod_type_metrics: Dict[str, Any] = {}

    for m in models:
        eval_rows = (
            db.query(ModelEvaluation)
            .filter(ModelEvaluation.model_id == m.id)
            .order_by(ModelEvaluation.evaluated_at.desc(), ModelEvaluation.id.desc())
            .all()
        )
        latest_eval = eval_rows[0] if eval_rows else None
        latest_json = (latest_eval.metrics_json or {}) if latest_eval else {}

        psi = latest_eval.data_drift_psi if latest_eval else 0.0
        drift_status = latest_eval.model_drift_status if latest_eval else "unknown"

        artifact_ok = True
        training_period = (m.feature_schema_json or {}).get("observation_date_range")
        by_city_metrics: Dict[str, Any] = latest_json.get("by_city") or {}
        by_segment_metrics: Dict[str, Any] = latest_json.get("by_property_type") or {}
        trained_city_ids: List[int] = list((m.feature_schema_json or {}).get("trained_city_ids") or [])

        if m.engine_type == "valuation":
            artifact_path = resolve_artifact_path(m.artifact_path)
            artifact_ok = bool(artifact_path and artifact_path.exists())
            if artifact_ok:
                try:
                    bundle = joblib.load(artifact_path)
                    training_period = training_period or bundle.get("observation_date_range")
                    by_city_metrics = by_city_metrics or (bundle.get("by_city_metrics") or {})
                    by_segment_metrics = by_segment_metrics or (bundle.get("by_property_type_metrics") or {})
                    trained_city_ids = trained_city_ids or list(bundle.get("trained_city_ids") or [])
                    if m.status == "production":
                        prod_bundle_city_ids = set(trained_city_ids)
                        prod_city_metrics = by_city_metrics
                        prod_type_metrics = by_segment_metrics
                    train_samples = np.array(bundle.get("train_distribution_samples", []), dtype=np.float64)
                    if len(train_samples) >= 10 and len(actual_dist) >= 10:
                        psi = compute_psi(train_samples, actual_dist)
                        drift_status = "stable" if psi < 0.10 else ("moderate_shift" if psi < 0.25 else "drift_detected")
                        if latest_eval:
                            latest_eval.data_drift_psi = psi
                            latest_eval.model_drift_status = drift_status
                except Exception:
                    artifact_ok = False
        elif m.engine_type == "forecasting":
            # Summarize geography/horizon backtests as segment breakdown
            for ev in eval_rows:
                key = f"{ev.geography_scope} ({ev.horizon_months}m)" if ev.horizon_months else ev.geography_scope
                by_segment_metrics[key] = {
                    "mae": ev.mae,
                    "rmse": ev.rmse,
                    "mape": ev.mape,
                    "wape": ev.wape,
                    "directional_accuracy": ev.directional_accuracy,
                    "origins_evaluated": (ev.metrics_json or {}).get("origins_evaluated"),
                    "skill_vs_baseline_pct": (ev.metrics_json or {}).get("skill_vs_baseline_pct"),
                }
            if not training_period:
                obs_min = db.query(func.min(MarketObservation.period_date)).scalar()
                obs_max = db.query(func.max(MarketObservation.period_date)).scalar()
                if obs_min and obs_max:
                    training_period = {"min_date": obs_min.isoformat(), "max_date": obs_max.isoformat()}

        op_state = _derive_operational_state(m, eval_rows, artifact_ok)

        history_records = [
            {
                "evaluation_id": ev.id,
                "geography_scope": ev.geography_scope,
                "horizon_months": ev.horizon_months,
                "mae": ev.mae,
                "rmse": ev.rmse,
                "mape": ev.mape,
                "wape": ev.wape,
                "r2_score": ev.r2_score,
                "directional_accuracy": ev.directional_accuracy,
                "interval_coverage": ev.interval_coverage,
                "data_drift_psi": ev.data_drift_psi,
                "model_drift_status": ev.model_drift_status,
                "validation_passed": ev.validation_passed,
                "evaluated_at": ev.evaluated_at.isoformat() if ev.evaluated_at else None,
            }
            for ev in eval_rows[:20]
        ]

        summary_models.append(
            {
                "id": m.id,
                "model_name": m.model_name,
                "engine_type": m.engine_type,
                "algorithm": m.algorithm,
                "version": m.version,
                "status": m.status,
                "operational_state": op_state,
                "artifact_verified": artifact_ok,
                "training_data_origin": m.training_data_origin,
                "training_rows": m.training_rows,
                "training_period": training_period,
                "trained_at": m.trained_at.isoformat(),
                "mlflow_run_id": m.mlflow_run_id,
                "validation_methodology": VALIDATION_METHODOLOGY_MAP.get(m.engine_type, "Holdout evaluation"),
                "limitations": m.limitations,
                "evaluation": {
                    "geography_scope": latest_eval.geography_scope if latest_eval else None,
                    "horizon_months": latest_eval.horizon_months if latest_eval else None,
                    "train_mae": latest_json.get("train_mae"),
                    "baseline_rmse": latest_json.get("baseline_rmse"),
                    "skill_vs_baseline_pct": latest_json.get("skill_vs_baseline_pct"),
                    "mae": latest_eval.mae if latest_eval else None,
                    "rmse": latest_eval.rmse if latest_eval else None,
                    "mape": latest_eval.mape if latest_eval else None,
                    "wape": latest_eval.wape if latest_eval else None,
                    "r2_score": latest_eval.r2_score if latest_eval else None,
                    "directional_accuracy": latest_eval.directional_accuracy if latest_eval else None,
                    "interval_coverage": latest_eval.interval_coverage if latest_eval else None,
                    "precision": latest_json.get("precision"),
                    "recall": latest_json.get("recall"),
                    "f1_score": latest_json.get("f1_score"),
                    "false_positive_rate": latest_json.get("false_positive_rate"),
                    "data_drift_psi": psi,
                    "model_drift_status": drift_status,
                    "validation_passed": latest_eval.validation_passed if latest_eval else False,
                    "evaluated_at": latest_eval.evaluated_at.isoformat() if latest_eval and latest_eval.evaluated_at else None,
                },
                "city_performance": by_city_metrics,
                "segment_performance": by_segment_metrics,
                "evaluation_history": history_records,
            }
        )

    db.commit()

    # Honest catalog of unavailable / untrained candidate engines
    unavailable_catalog: List[Dict[str, Any]] = []
    if not HAS_CATBOOST and (not engine_type_filter or engine_type_filter == "valuation"):
        unavailable_catalog.append(
            {
                "model_name": "CatBoostValuation",
                "engine_type": "valuation",
                "algorithm": "CatBoostRegressor",
                "operational_state": "unavailable",
                "reason": "CatBoost wheel is not installed in the current runtime environment; LightGBM fallback evaluated instead.",
            }
        )
    if (not engine_type_filter or engine_type_filter == "forecasting") and not any(
        m["engine_type"] == "forecasting" for m in summary_models
    ):
        unavailable_catalog.append(
            {
                "model_name": "ForecastingEngineSuite",
                "engine_type": "forecasting",
                "algorithm": "HoltWintersETS / SARIMAX / XGBoostLag",
                "operational_state": "untrained",
                "reason": "No forecasting backtest evaluation has been persisted yet; run a forecast query to evaluate eligible NCR series.",
            }
        )
    if (not engine_type_filter or engine_type_filter == "anomaly") and not any(
        m["engine_type"] == "anomaly" for m in summary_models
    ):
        unavailable_catalog.append(
            {
                "model_name": "Prophecy-Anomaly-Surveillance-v1",
                "engine_type": "anomaly",
                "algorithm": "IsolationForest+DBSCAN+RobustMAD",
                "operational_state": "untrained",
                "reason": "No Engine C anomaly benchmark evaluation has been recorded yet; run an anomaly scan.",
            }
        )

    # National Multi-City Unified Model Availability Matrix
    states_map = {s.id: s for s in db.query(State).all()}
    cities = db.query(City).order_by(City.is_pilot.desc(), City.data_coverage_score.desc(), City.name.asc()).all()

    obs_total_months: Dict[int, int] = {}
    obs_verified_months: Dict[int, int] = {}
    for cid, is_syn, cnt in (
        db.query(
            MarketObservation.city_id,
            MarketObservation.is_synthetic,
            func.count(func.distinct(MarketObservation.period_date)),
        )
        .filter(
            MarketObservation.property_category == "apartment",
            MarketObservation.property_segment == "residential",
            MarketObservation.observation_type == "asking_price",
            MarketObservation.validation_status == "validated",
        )
        .group_by(MarketObservation.city_id, MarketObservation.is_synthetic)
        .all()
    ):
        obs_total_months[cid] = obs_total_months.get(cid, 0) + int(cnt)
        if not is_syn:
            obs_verified_months[cid] = obs_verified_months.get(cid, 0) + int(cnt)

    verified_lst_counts = dict(
        db.query(Locality.city_id, func.count(PropertyListing.id))
        .join(PropertyListing, PropertyListing.locality_id == Locality.id)
        .filter(
            PropertyListing.validation_status == "validated",
            PropertyListing.is_duplicate.is_(False),
            PropertyListing.is_synthetic.is_(False),
        )
        .group_by(Locality.city_id)
        .all()
    )
    total_lst_counts = dict(
        db.query(Locality.city_id, func.count(PropertyListing.id))
        .join(PropertyListing, PropertyListing.locality_id == Locality.id)
        .filter(PropertyListing.validation_status == "validated", PropertyListing.is_duplicate.is_(False))
        .group_by(Locality.city_id)
        .all()
    )

    anom_city_counts = dict(db.query(Anomaly.city_id, func.count(Anomaly.id)).group_by(Anomaly.city_id).all())

    prod_val_model = next(
        (m for m in summary_models if m["engine_type"] == "valuation" and m["status"] == "production"),
        None,
    )
    has_val_prod = prod_val_model is not None
    prod_val_op = prod_val_model["operational_state"] if prod_val_model else "unavailable"

    fc_models = [m for m in summary_models if m["engine_type"] == "forecasting"]
    has_verified_fc_model = any(m["operational_state"] == "trained" for m in fc_models)
    evaluated_fc_cities = {
        h["geography_scope"].split("[")[0].strip()
        for m in fc_models
        for h in (m.get("evaluation_history") or [])
        if h.get("validation_passed") and h.get("geography_scope")
    }

    anom_models = [m for m in summary_models if m["engine_type"] == "anomaly"]
    has_verified_anom_model = any(m["operational_state"] == "trained" for m in anom_models)
    has_demo_anom_model = any(m["operational_state"] == "demonstration-only" for m in anom_models)

    city_model_coverage: List[Dict[str, Any]] = []
    for c in cities:
        st = states_map.get(c.state_id)
        months = int(obs_total_months.get(c.id, 0))
        verified_months = int(obs_verified_months.get(c.id, 0))
        verified_lst = int(verified_lst_counts.get(c.id, 0))
        total_lst = int(total_lst_counts.get(c.id, 0))

        # Engine A: Valuation requires trained production artifact + city holdout coverage; only TRAINED when non-synthetic
        val_available = has_val_prod and c.id in prod_bundle_city_ids
        if val_available:
            if prod_val_op == "trained" and verified_lst > 0:
                val_state = "trained"
            elif prod_val_op == "demonstration-only":
                val_state = "demonstration-only"
            else:
                val_state = "unvalidated"
        else:
            val_state = "unavailable"

        # Engine B: Forecasting requires sufficient historical depth + validated series (never TRAINED on synthetic history)
        fc_horizons = [h for h, req in [(3, 12), (6, 12), (12, 18), (24, 24), (36, 36)] if months >= req]
        if fc_horizons:
            if verified_months >= 12:
                fc_state = "trained" if (has_verified_fc_model and c.name in evaluated_fc_cities) else "unvalidated"
            else:
                fc_state = "demonstration-only"
        else:
            fc_state = "unavailable" if months > 0 else "untrained"

        # Engine C: Surveillance requires registered & evaluated Engine C model + validated city cohort (never infer TRAINED from status string)
        anom_cnt = int(anom_city_counts.get(c.id, 0))
        if verified_months >= 6 and verified_lst >= 20 and has_verified_anom_model:
            surv_state = "trained"
        elif has_demo_anom_model and months >= 12 and (c.is_pilot or total_lst >= 20):
            surv_state = "demonstration-only"
        elif months > 0 or anom_cnt > 0:
            surv_state = "unvalidated"
        else:
            surv_state = "unavailable"
        city_model_coverage.append(
            {
                "city_id": c.id,
                "city_name": c.name,
                "state_name": st.name if st else "",
                "data_availability_status": c.data_availability_status,
                "observation_months": months,
                "valuation_status": val_state,
                "valuation_holdout_metrics": prod_city_metrics.get(c.name) if val_available else None,
                "forecasting_status": fc_state,
                "supported_forecast_horizons": fc_horizons,
                "surveillance_status": surv_state,
                "open_or_tracked_anomalies": anom_cnt,
            }
        )

    # Integrate Phase 1 Data Trust summary so Reliability Scorecard displays data-provenance dependency
    trust_report = compute_data_trust_and_provenance_report(db)
    trust_scorecard = trust_report["quality_scorecard"]

    state_counts = {
        "trained": sum(1 for m in summary_models if m["operational_state"] == "trained"),
        "demonstration_only": sum(1 for m in summary_models if m["operational_state"] == "demonstration-only"),
        "untrained": sum(1 for m in summary_models if m["operational_state"] == "untrained")
        + sum(1 for u in unavailable_catalog if u["operational_state"] == "untrained"),
        "unavailable": sum(1 for m in summary_models if m["operational_state"] == "unavailable")
        + sum(1 for u in unavailable_catalog if u["operational_state"] == "unavailable"),
    }

    return {
        "total_registered_models": len(summary_models),
        "state_counts": state_counts,
        "production_models": [m for m in summary_models if m["status"] == "production"],
        "models": summary_models,
        "unavailable_catalog": unavailable_catalog,
        "city_model_coverage": city_model_coverage,
        "segment_summary": prod_type_metrics,
        "data_trust_link": {
            "overall_data_trust_score": trust_scorecard["overall_data_trust_score"],
            "pipeline_hygiene_score": trust_scorecard["pipeline_hygiene_score"],
            "trust_tier": trust_scorecard["trust_tier"],
            "verified_official_sources": trust_report["inventory"]["verified_official_sources"],
            "synthetic_listings": trust_report["inventory"]["synthetic_listings"],
            "real_listings": trust_report["inventory"]["real_listings"],
            "latest_observation_period": trust_report["freshness_summary"]["latest_observation_period"],
            "disclosure": (
                "Model accuracy reflects holdout/backtest metrics on current database cohorts "
                "(currently synthetic_demo for NCR pilot) and depends directly on Phase 1 source verification."
            ),
        },
    }
