from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from scipy.stats import ks_2samp
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.db.models import (
    Anomaly,
    City,
    DataQualityResult,
    Locality,
    ModelEvaluation,
    ModelRegistry,
    Notification,
    Prediction,
    PredictionEvaluation,
    PropertyListing,
)
from data_engine.pipeline.trust_report import compute_data_trust_and_provenance_report


def _compute_robust_psi(expected: np.ndarray, actual: np.ndarray) -> float:
    """
    Population Stability Index with:
      - Adaptive bin count for moderate sample sizes (min 25 samples/bin where possible)
      - Infinite outer bin bounds so out-of-range shifts are captured in tails
      - Constant-reference handling so a flat reference -> shifted actual never returns 0.0
    """
    if len(expected) < 10 or len(actual) < 10:
        return 0.0

    exp_unique = np.unique(expected)
    if len(exp_unique) == 1:
        val = float(exp_unique[0])
        edges = np.array([-np.inf, val - 1e-6, val + 1e-6, np.inf], dtype=np.float64)
    else:
        n_bins = min(10, max(4, len(expected) // 25))
        quantiles = np.linspace(0.0, 1.0, n_bins + 1)[1:-1]
        inner = np.unique(np.quantile(expected, quantiles))
        if len(inner) == 0:
            med = float(np.median(expected))
            edges = np.array([-np.inf, med - 1e-6, med + 1e-6, np.inf], dtype=np.float64)
        else:
            # Offset upper-closed edge by 1e-6 so tied mass at the min/median falls cleanly below strictly larger shifted values
            shifted_inner = np.unique(inner + 1e-6)
            max_exp = float(np.max(expected)) + 1e-6
            if max_exp > shifted_inner[-1]:
                edges = np.concatenate(([-np.inf], shifted_inner, [max_exp, np.inf]))
            else:
                edges = np.concatenate(([-np.inf], shifted_inner, [np.inf]))

    exp_counts, _ = np.histogram(expected, bins=edges)
    act_counts, _ = np.histogram(actual, bins=edges)
    exp_pct = np.clip(exp_counts / max(1, len(expected)), 1e-3, 1.0)
    act_pct = np.clip(act_counts / max(1, len(actual)), 1e-3, 1.0)
    psi = float(np.sum((act_pct - exp_pct) * np.log(act_pct / exp_pct)))
    return round(max(0.0, psi), 4)


MIN_DRIFT_SAMPLES = 20
MIN_PREDICTION_SAMPLES = 10
MIN_OUTCOME_EVAL_SAMPLES = 5

PSI_WARNING = 0.10
PSI_CRITICAL = 0.25
TVD_WARNING = 0.10
TVD_CRITICAL = 0.20
MISSING_DELTA_WARNING = 0.08
MISSING_DELTA_CRITICAL = 0.18

SEVERITY_RANK = {
    "insufficient_data": 0,
    "unavailable": 0,
    "normal": 1,
    "warning": 2,
    "critical": 3,
}


def _worst_severity(severities: List[str]) -> str:
    if not severities:
        return "insufficient_data"
    if all(s in {"insufficient_data", "unavailable"} for s in severities):
        return "insufficient_data"
    ranked = max(severities, key=lambda s: SEVERITY_RANK.get(s, 0))
    return ranked


def compute_numeric_drift(
    reference_vals: List[float],
    current_vals: List[float],
    feature_name: str,
    min_samples: int = MIN_DRIFT_SAMPLES,
) -> Dict[str, Any]:
    """Computes PSI, Kolmogorov-Smirnov test, and summary shifts with strict minimum-sample gating."""
    ref_clean = np.array([float(v) for v in reference_vals if v is not None and np.isfinite(v)], dtype=np.float64)
    cur_clean = np.array([float(v) for v in current_vals if v is not None and np.isfinite(v)], dtype=np.float64)

    if len(ref_clean) < min_samples or len(cur_clean) < min_samples:
        return {
            "feature": feature_name,
            "feature_type": "numerical",
            "data_sufficiency": "insufficient_data",
            "severity": "insufficient_data",
            "reference_count": int(len(ref_clean)),
            "current_count": int(len(cur_clean)),
            "min_required_per_window": min_samples,
            "psi": None,
            "ks_statistic": None,
            "ks_p_value": None,
            "reference_mean": round(float(np.mean(ref_clean)), 4) if len(ref_clean) else None,
            "current_mean": round(float(np.mean(cur_clean)), 4) if len(cur_clean) else None,
            "mean_shift_pct": None,
            "threshold_note": f"Requires >= {min_samples} samples per window.",
        }

    psi = _compute_robust_psi(ref_clean, cur_clean)
    ks_res = ks_2samp(ref_clean, cur_clean)
    ks_stat = round(float(ks_res.statistic), 4)
    ks_p = round(float(ks_res.pvalue), 6)

    ref_mean = float(np.mean(ref_clean))
    cur_mean = float(np.mean(cur_clean))
    shift_pct = ((cur_mean - ref_mean) / abs(ref_mean) * 100.0) if abs(ref_mean) > 1e-9 else 0.0

    if psi >= PSI_CRITICAL or (ks_p < 0.01 and ks_stat >= 0.30):
        severity = "critical"
    elif psi >= PSI_WARNING or (ks_p < 0.05 and ks_stat >= 0.20):
        severity = "warning"
    else:
        severity = "normal"

    return {
        "feature": feature_name,
        "feature_type": "numerical",
        "data_sufficiency": "sufficient",
        "severity": severity,
        "reference_count": int(len(ref_clean)),
        "current_count": int(len(cur_clean)),
        "min_required_per_window": min_samples,
        "psi": psi,
        "ks_statistic": ks_stat,
        "ks_p_value": ks_p,
        "reference_mean": round(ref_mean, 4),
        "current_mean": round(cur_mean, 4),
        "mean_shift_pct": round(shift_pct, 2),
        "threshold_note": f"PSI warning >= {PSI_WARNING}, critical >= {PSI_CRITICAL}; KS alpha=0.05.",
    }


def compute_categorical_drift(
    reference_cats: List[Optional[str]],
    current_cats: List[Optional[str]],
    feature_name: str,
    min_samples: int = MIN_DRIFT_SAMPLES,
) -> Dict[str, Any]:
    """Computes category share distributions and Total Variation Distance (TVD)."""
    ref_list = [str(c) if c is not None else "missing" for c in reference_cats]
    cur_list = [str(c) if c is not None else "missing" for c in current_cats]

    if len(ref_list) < min_samples or len(cur_list) < min_samples:
        return {
            "feature": feature_name,
            "feature_type": "categorical",
            "data_sufficiency": "insufficient_data",
            "severity": "insufficient_data",
            "reference_count": len(ref_list),
            "current_count": len(cur_list),
            "tvd": None,
            "max_share_delta_pct": None,
            "reference_shares": {},
            "current_shares": {},
            "threshold_note": f"Requires >= {min_samples} samples per window.",
        }

    keys = sorted(set(ref_list) | set(cur_list))
    ref_shares = {k: round(ref_list.count(k) / len(ref_list), 4) for k in keys}
    cur_shares = {k: round(cur_list.count(k) / len(cur_list), 4) for k in keys}

    deltas = [abs(cur_shares[k] - ref_shares[k]) for k in keys]
    tvd = round(0.5 * sum(deltas), 4)
    max_delta_pct = round(max(deltas) * 100.0, 2) if deltas else 0.0

    if tvd >= TVD_CRITICAL:
        severity = "critical"
    elif tvd >= TVD_WARNING:
        severity = "warning"
    else:
        severity = "normal"

    return {
        "feature": feature_name,
        "feature_type": "categorical",
        "data_sufficiency": "sufficient",
        "severity": severity,
        "reference_count": len(ref_list),
        "current_count": len(cur_list),
        "tvd": tvd,
        "max_share_delta_pct": max_delta_pct,
        "reference_shares": ref_shares,
        "current_shares": cur_shares,
        "threshold_note": f"TVD warning >= {TVD_WARNING}, critical >= {TVD_CRITICAL}.",
    }


def compute_missing_rate_drift(
    ref_missing: int,
    ref_total: int,
    curr_missing: int,
    curr_total: int,
    feature_name: str,
    min_samples: int = MIN_DRIFT_SAMPLES,
) -> Dict[str, Any]:
    """Monitors missing-value or invalid-record fraction changes across cohorts."""
    if ref_total < min_samples or curr_total < min_samples:
        return {
            "feature": feature_name,
            "data_sufficiency": "insufficient_data",
            "severity": "insufficient_data",
            "reference_rate_pct": round((ref_missing / ref_total * 100.0), 2) if ref_total else None,
            "current_rate_pct": round((curr_missing / curr_total * 100.0), 2) if curr_total else None,
            "rate_delta_pp": None,
            "reference_count": ref_total,
            "current_count": curr_total,
        }

    r_rate = ref_missing / ref_total
    c_rate = curr_missing / curr_total
    delta = c_rate - r_rate

    if abs(delta) >= MISSING_DELTA_CRITICAL:
        severity = "critical"
    elif abs(delta) >= MISSING_DELTA_WARNING:
        severity = "warning"
    else:
        severity = "normal"

    return {
        "feature": feature_name,
        "data_sufficiency": "sufficient",
        "severity": severity,
        "reference_rate_pct": round(r_rate * 100.0, 2),
        "current_rate_pct": round(c_rate * 100.0, 2),
        "rate_delta_pp": round(delta * 100.0, 2),
        "reference_count": ref_total,
        "current_count": curr_total,
    }


def evaluate_comprehensive_model_drift(
    db: Session,
    model_id: Optional[int] = None,
    city_id: Optional[int] = None,
    property_segment: Optional[str] = None,
    engine_type: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Phase 6 unified Model Drift Monitoring across:
      1. Input Data Drift (numerical PSI/KS, categorical TVD, missing & invalid rates)
      2. Prediction Drift (separate output distribution & unavailability spikes)
      3. Model Performance Drift (actual PredictionEvaluation outcomes vs holdout baseline)
      4. Historical Drift Trends, Open Drift Alerts & Retraining Guardrail Recommendations
    """
    models_q = db.query(ModelRegistry).order_by(ModelRegistry.trained_at.desc(), ModelRegistry.id.desc())
    if engine_type:
        models_q = models_q.filter(ModelRegistry.engine_type == engine_type)
    all_models = models_q.all()

    target_model: Optional[ModelRegistry] = None
    if model_id is not None:
        target_model = next((m for m in all_models if m.id == model_id), None)
    if target_model is None:
        target_model = next((m for m in all_models if m.status == "production"), None) or (all_models[0] if all_models else None)

    city_obj = db.query(City).filter(City.id == city_id).first() if city_id is not None else None

    # 1. Input Data Drift on validated PropertyListings (chronological Reference 70% vs Current 30%)
    list_q = (
        db.query(PropertyListing, Locality)
        .join(Locality, PropertyListing.locality_id == Locality.id)
        .filter(PropertyListing.validation_status == "validated", PropertyListing.is_duplicate.is_(False))
        .order_by(PropertyListing.event_timestamp.asc())
    )
    if city_id is not None:
        list_q = list_q.filter(Locality.city_id == city_id)
    if property_segment:
        list_q = list_q.filter(PropertyListing.property_segment == property_segment)
    list_rows = [r[0] for r in list_q.all()]

    ref_period = None
    cur_period = None
    if len(list_rows) >= MIN_DRIFT_SAMPLES * 2:
        split_idx = int(len(list_rows) * 0.70)
        ref_rows = list_rows[:split_idx]
        cur_rows = list_rows[split_idx:]
        ref_period = {
            "start": ref_rows[0].event_timestamp.date().isoformat(),
            "end": ref_rows[-1].event_timestamp.date().isoformat(),
        }
        cur_period = {
            "start": cur_rows[0].event_timestamp.date().isoformat(),
            "end": cur_rows[-1].event_timestamp.date().isoformat(),
        }
    else:
        split_idx = len(list_rows) // 2
        ref_rows = list_rows[:split_idx]
        cur_rows = list_rows[split_idx:]
        if ref_rows:
            ref_period = {
                "start": ref_rows[0].event_timestamp.date().isoformat(),
                "end": ref_rows[-1].event_timestamp.date().isoformat(),
            }
        if cur_rows:
            cur_period = {
                "start": cur_rows[0].event_timestamp.date().isoformat(),
                "end": cur_rows[-1].event_timestamp.date().isoformat(),
            }

    numeric_features: List[Tuple[str, Any]] = [
        ("price_per_sqft_inr", lambda r: r.price_per_sqft_inr),
        ("built_up_area_sqft", lambda r: r.built_up_area_sqft),
        ("property_age_years", lambda r: r.property_age_years),
        ("bedrooms", lambda r: r.bedrooms),
        ("floor_number", lambda r: r.floor_number),
    ]
    numerical_drifts = [
        compute_numeric_drift(
            [fn(r) for r in ref_rows],
            [fn(r) for r in cur_rows],
            fname,
        )
        for fname, fn in numeric_features
    ]

    categorical_drifts = [
        compute_categorical_drift(
            [r.property_type for r in ref_rows],
            [r.property_type for r in cur_rows],
            "property_type",
        ),
        compute_categorical_drift(
            [r.condition for r in ref_rows],
            [r.condition for r in cur_rows],
            "condition",
        ),
    ]

    missing_drifts = [
        compute_missing_rate_drift(
            sum(1 for r in ref_rows if r.carpet_area_sqft is None),
            len(ref_rows),
            sum(1 for r in cur_rows if r.carpet_area_sqft is None),
            len(cur_rows),
            "carpet_area_sqft_missing_rate",
        )
    ]

    quarantined_cnt = db.query(DataQualityResult).filter(DataQualityResult.status == "quarantined").count()
    total_dq_cnt = db.query(DataQualityResult).count()
    invalid_rate_pct = round((quarantined_cnt / total_dq_cnt * 100.0), 2) if total_dq_cnt else 0.0

    input_all_sev = (
        [f["severity"] for f in numerical_drifts]
        + [f["severity"] for f in categorical_drifts]
        + [f["severity"] for f in missing_drifts]
    )
    input_overall_status = _worst_severity(input_all_sev)
    affected_features = [
        f["feature"]
        for f in (numerical_drifts + categorical_drifts + missing_drifts)
        if f["severity"] in {"warning", "critical"}
    ]

    input_data_drift = {
        "status": input_overall_status,
        "data_sufficiency": "sufficient" if (len(ref_rows) >= MIN_DRIFT_SAMPLES and len(cur_rows) >= MIN_DRIFT_SAMPLES) else "insufficient_data",
        "reference_period": ref_period,
        "current_period": cur_period,
        "reference_sample_size": len(ref_rows),
        "current_sample_size": len(cur_rows),
        "affected_features": affected_features,
        "numerical_features": numerical_drifts,
        "categorical_features": categorical_drifts,
        "missing_and_invalid_rates": {
            "missing_value_checks": missing_drifts,
            "quarantined_quality_checks": quarantined_cnt,
            "total_quality_checks": total_dq_cnt,
            "invalid_record_rate_pct": invalid_rate_pct,
        },
        "is_synthetic_cohort": all(r.is_synthetic for r in list_rows) if list_rows else True,
    }

    # 2. Prediction Drift Monitoring (strictly separated from Input Data Drift)
    pred_q = db.query(Prediction).order_by(Prediction.created_at.asc(), Prediction.id.asc())
    if target_model is not None:
        pred_q = pred_q.filter(Prediction.model_id == target_model.id)
    if city_id is not None:
        pred_q = pred_q.filter(Prediction.city_id == city_id)
    pred_rows = pred_q.all()

    unavail_total = sum(1 for p in pred_rows if p.data_sufficiency_status != "sufficient")
    unavail_rate_pct = round((unavail_total / len(pred_rows) * 100.0), 2) if pred_rows else 0.0

    if len(pred_rows) >= MIN_PREDICTION_SAMPLES * 2:
        p_mid = len(pred_rows) // 2
        p_ref = pred_rows[:p_mid]
        p_cur = pred_rows[p_mid:]
        p_num = compute_numeric_drift(
            [p.predicted_value for p in p_ref],
            [p.predicted_value for p in p_cur],
            "predicted_value",
            min_samples=MIN_PREDICTION_SAMPLES,
        )
        ref_unavail = sum(1 for p in p_ref if p.data_sufficiency_status != "sufficient") / max(1, len(p_ref))
        cur_unavail = sum(1 for p in p_cur if p.data_sufficiency_status != "sufficient") / max(1, len(p_cur))
        unavail_delta_pp = round((cur_unavail - ref_unavail) * 100.0, 2)
        pred_sev = p_num["severity"]
        if abs(unavail_delta_pp) >= 20.0 and pred_sev == "normal":
            pred_sev = "warning"

        prediction_drift = {
            "status": pred_sev,
            "data_sufficiency": "sufficient",
            "reference_sample_size": len(p_ref),
            "current_sample_size": len(p_cur),
            "reference_period": {
                "start": p_ref[0].created_at.date().isoformat(),
                "end": p_ref[-1].created_at.date().isoformat(),
            },
            "current_period": {
                "start": p_cur[0].created_at.date().isoformat(),
                "end": p_cur[-1].created_at.date().isoformat(),
            },
            "psi": p_num["psi"],
            "ks_statistic": p_num["ks_statistic"],
            "ks_p_value": p_num["ks_p_value"],
            "reference_mean_predicted": p_num["reference_mean"],
            "current_mean_predicted": p_num["current_mean"],
            "mean_shift_pct": p_num["mean_shift_pct"],
            "unavailable_rate_pct": unavail_rate_pct,
            "unavailable_rate_delta_pp": unavail_delta_pp,
            "simulated_predictions_count": sum(1 for p in pred_rows if p.is_simulated),
            "note": "Monitors model output distributions independently of input feature drift.",
        }
    else:
        prediction_drift = {
            "status": "insufficient_data",
            "data_sufficiency": "insufficient_data",
            "reference_sample_size": len(pred_rows) // 2,
            "current_sample_size": len(pred_rows) - (len(pred_rows) // 2),
            "total_predictions_logged": len(pred_rows),
            "min_required_total": MIN_PREDICTION_SAMPLES * 2,
            "psi": None,
            "ks_statistic": None,
            "ks_p_value": None,
            "reference_mean_predicted": None,
            "current_mean_predicted": None,
            "mean_shift_pct": None,
            "unavailable_rate_pct": unavail_rate_pct,
            "unavailable_rate_delta_pp": None,
            "simulated_predictions_count": sum(1 for p in pred_rows if p.is_simulated),
            "note": (
                f"Prediction drift withheld: requires >= {MIN_PREDICTION_SAMPLES * 2} logged predictions "
                f"({MIN_PREDICTION_SAMPLES} reference + {MIN_PREDICTION_SAMPLES} current) for scoped model."
            ),
        }

    # 3. Model Performance Drift (strictly against actual observed PredictionEvaluation outcomes)
    baseline_eval = None
    if target_model is not None:
        ev_q = db.query(ModelEvaluation).filter(ModelEvaluation.model_id == target_model.id)
        if city_obj:
            city_ev = ev_q.filter(ModelEvaluation.geography_scope == city_obj.name).order_by(desc(ModelEvaluation.evaluated_at)).first()
            baseline_eval = city_ev or ev_q.order_by(desc(ModelEvaluation.evaluated_at)).first()
        else:
            baseline_eval = ev_q.order_by(desc(ModelEvaluation.evaluated_at)).first()

    pe_q = (
        db.query(PredictionEvaluation, Prediction)
        .join(Prediction, PredictionEvaluation.prediction_id == Prediction.id)
        .order_by(PredictionEvaluation.evaluated_at.asc())
    )
    if target_model is not None:
        pe_q = pe_q.filter(Prediction.model_id == target_model.id)
    if city_id is not None:
        pe_q = pe_q.filter(Prediction.city_id == city_id)
    pe_rows = pe_q.all()

    if len(pe_rows) >= MIN_OUTCOME_EVAL_SAMPLES:
        abs_errs = np.array([pe.absolute_error for pe, _ in pe_rows], dtype=np.float64)
        pct_errs = np.array([pe.percentage_error for pe, _ in pe_rows], dtype=np.float64)
        sq_errs = np.array([(pe.actual_value - pr.predicted_value) ** 2 for pe, pr in pe_rows], dtype=np.float64)
        actuals = np.array([pe.actual_value for pe, _ in pe_rows], dtype=np.float64)
        cov = float(np.mean([1.0 if pe.within_interval else 0.0 for pe, _ in pe_rows]))

        cur_mae = round(float(np.mean(abs_errs)), 2)
        cur_rmse = round(float(np.sqrt(np.mean(sq_errs))), 2)
        cur_mape = round(float(np.mean(pct_errs)), 2)
        cur_wape = round(float(np.sum(abs_errs) / max(1e-6, np.sum(np.abs(actuals))) * 100.0), 2)

        dir_acc: Optional[float] = None
        if len(pe_rows) >= 2:
            # Directional agreement between consecutive actual vs predicted changes
            dir_hits = []
            for i in range(1, len(pe_rows)):
                prev_act = pe_rows[i - 1][0].actual_value
                act_dir = pe_rows[i][0].actual_value - prev_act
                pred_dir = pe_rows[i][1].predicted_value - prev_act
                dir_hits.append(1.0 if (act_dir >= 0 and pred_dir >= 0) or (act_dir < 0 and pred_dir < 0) else 0.0)
            dir_acc = round(float(np.mean(dir_hits) * 100.0), 2)

        base_rmse = baseline_eval.rmse if baseline_eval else None
        base_cov = baseline_eval.interval_coverage if baseline_eval else None
        rmse_change_pct = round(((cur_rmse - base_rmse) / base_rmse * 100.0), 2) if (base_rmse and base_rmse > 0) else None
        cov_delta_pp = round((cov - base_cov) * 100.0, 2) if base_cov is not None else None

        perf_sev = "normal"
        if (rmse_change_pct is not None and rmse_change_pct >= 30.0) or (cov_delta_pp is not None and cov_delta_pp <= -20.0):
            perf_sev = "critical"
        elif (rmse_change_pct is not None and rmse_change_pct >= 15.0) or (cov_delta_pp is not None and cov_delta_pp <= -10.0):
            perf_sev = "warning"

        performance_drift = {
            "status": perf_sev,
            "data_sufficiency": "sufficient",
            "evaluation_sample_size": len(pe_rows),
            "observation_period": {
                "start": pe_rows[0][0].evaluated_at.date().isoformat(),
                "end": pe_rows[-1][0].evaluated_at.date().isoformat(),
            },
            "current_metrics": {
                "mae": cur_mae,
                "rmse": cur_rmse,
                "mape": cur_mape,
                "wape": cur_wape,
                "interval_coverage": round(cov, 4),
                "directional_accuracy": dir_acc,
            },
            "baseline_metrics": {
                "mae": baseline_eval.mae if baseline_eval else None,
                "rmse": base_rmse,
                "mape": baseline_eval.mape if baseline_eval else None,
                "interval_coverage": base_cov,
                "geography_scope": baseline_eval.geography_scope if baseline_eval else None,
            },
            "rmse_change_pct": rmse_change_pct,
            "interval_coverage_delta_pp": cov_delta_pp,
            "note": "Computed strictly against post-prediction observed outcomes in PredictionEvaluation (not training metrics).",
        }
    else:
        performance_drift = {
            "status": "unavailable",
            "data_sufficiency": "insufficient_data",
            "evaluation_sample_size": len(pe_rows),
            "min_required_outcomes": MIN_OUTCOME_EVAL_SAMPLES,
            "observation_period": None,
            "current_metrics": None,
            "baseline_metrics": {
                "mae": baseline_eval.mae if baseline_eval else None,
                "rmse": baseline_eval.rmse if baseline_eval else None,
                "mape": baseline_eval.mape if baseline_eval else None,
                "interval_coverage": baseline_eval.interval_coverage if baseline_eval else None,
                "geography_scope": baseline_eval.geography_scope if baseline_eval else None,
            },
            "rmse_change_pct": None,
            "interval_coverage_delta_pp": None,
            "note": (
                f"Production performance drift unavailable: {len(pe_rows)}/{MIN_OUTCOME_EVAL_SAMPLES} verified post-prediction actual "
                "outcomes recorded in PredictionEvaluation. Baseline holdout metrics are never substituted for live production outcomes."
            ),
        }

    # 4. Overall Monitoring Status & Historical Drift Trends
    overall_status = _worst_severity(
        [input_data_drift["status"], prediction_drift["status"], performance_drift["status"]]
    )
    if overall_status == "insufficient_data" and len(list_rows) == 0:
        overall_status = "unavailable"

    hist_evals = (
        db.query(ModelEvaluation)
        .filter(ModelEvaluation.model_id == target_model.id)
        .order_by(ModelEvaluation.evaluated_at.asc())
        .limit(20)
        .all()
        if target_model
        else []
    )
    historical_drift_trends = [
        {
            "evaluated_at": ev.evaluated_at.isoformat() if ev.evaluated_at else None,
            "geography_scope": ev.geography_scope,
            "data_drift_psi": ev.data_drift_psi,
            "model_drift_status": ev.model_drift_status,
            "mae": ev.mae,
            "rmse": ev.rmse,
        }
        for ev in hist_evals
    ]

    # 5. Phase 1 Source Freshness & Methodology Change Disclosure
    trust = compute_data_trust_and_provenance_report(db)
    trust_sc = trust.get("quality_scorecard") or {}
    stale_or_offline_sources = [
        s["name"] for s in (trust.get("sources") or []) if s.get("connection_status") != "connected"
    ]

    # 6. Evidence-Based Retraining Recommendations (NO Auto-Retraining / NO Auto-Promotion)
    rationale: List[str] = []
    investigations: List[str] = []
    if performance_drift["status"] == "critical" or input_data_drift["status"] == "critical":
        rec_status = "retraining_candidate_recommended"
        recommended = True
        rationale.append(
            f"Critical drift detected (input_status={input_data_drift['status']}, performance_status={performance_drift['status']})."
        )
        rationale.append(
            "Explicit analyst/admin candidate retraining + chronological 80/20 holdout validation against baseline RMSE is recommended before any promotion."
        )
        investigations.extend(
            [
                f"Inspect shifted features: {', '.join(affected_features) or 'predicted_value'}",
                "Verify data ingestion methodology and unit normalization logs before retraining",
                "Compare candidate model out-of-sample RMSE against active production baseline",
            ]
        )
    elif input_data_drift["status"] == "warning" or prediction_drift["status"] == "warning" or performance_drift["status"] == "warning":
        rec_status = "monitor_and_audit_sources_first"
        recommended = False
        rationale.append(
            "Moderate drift warning observed; audit data source freshness, scraping/API schema changes, and quarantined checks before initiating retraining."
        )
        investigations.extend(
            [
                "Check Data Reliability Centre for stale feeds or collection methodology changes",
                f"Inspect features with warning shifts: {', '.join(affected_features) or 'output distribution'}",
                "Collect additional post-prediction outcomes to confirm true error degradation",
            ]
        )
    elif input_data_drift["status"] in {"insufficient_data", "unavailable"}:
        rec_status = "hold_insufficient_data"
        recommended = False
        rationale.append("Insufficient scoped sample volume to justify retraining; collect more validated observations first.")
        investigations.append("Check city/segment ingestion coverage in Data Reliability Centre")
    else:
        rec_status = "not_recommended_stable"
        recommended = False
        rationale.append("Input features and output checks are within stable PSI/KS thresholds; retain current validated model version.")
        investigations.append("Continue scheduled outcome matching in PredictionEvaluation")

    retraining_recommendation = {
        "recommended": recommended,
        "action_status": rec_status,
        "auto_retrain_executed": False,
        "auto_promotion_allowed": False,
        "validation_gate_required": "Chronological 80/20 split + RMSE improvement vs production baseline",
        "rationale": rationale,
        "recommended_investigations": investigations,
    }

    # 7. Open / Historical Drift Alerts from Anomaly table
    drift_alerts_q = db.query(Anomaly).filter(Anomaly.entity_type == "model_drift")
    if city_id is not None:
        drift_alerts_q = drift_alerts_q.filter(Anomaly.city_id == city_id)
    drift_alerts = drift_alerts_q.order_by(desc(Anomaly.detected_at)).limit(20).all()

    return {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "scope": {
            "city_id": city_id,
            "city_name": city_obj.name if city_obj else "All Modeled Cities",
            "property_segment": property_segment or "all",
            "engine_type": engine_type or (target_model.engine_type if target_model else "all"),
        },
        "monitored_model": {
            "id": target_model.id,
            "model_name": target_model.model_name,
            "version": target_model.version,
            "engine_type": target_model.engine_type,
            "status": target_model.status,
            "training_data_origin": target_model.training_data_origin,
            "trained_at": target_model.trained_at.isoformat(),
        }
        if target_model
        else None,
        "available_models": [
            {"id": m.id, "model_name": m.model_name, "version": m.version, "engine_type": m.engine_type, "status": m.status}
            for m in all_models
        ],
        "overall_status": overall_status,
        "input_data_drift": input_data_drift,
        "prediction_drift": prediction_drift,
        "model_performance_drift": performance_drift,
        "historical_drift_trends": historical_drift_trends,
        "retraining_recommendation": retraining_recommendation,
        "drift_alerts": [
            {
                "id": a.id,
                "anomaly_type": a.anomaly_type,
                "severity": a.severity,
                "status": a.status,
                "anomaly_score": a.anomaly_score,
                "explanation": a.explanation,
                "evidence": a.evidence_json,
                "detected_at": a.detected_at.isoformat(),
            }
            for a in drift_alerts
        ],
        "provenance_and_freshness": {
            "overall_data_trust_score": trust_sc.get("overall_data_trust_score"),
            "latest_observation_period": (trust.get("freshness_summary") or {}).get("latest_observation_period"),
            "offline_or_adapter_sources": stale_or_offline_sources,
            "methodology_change_warning": (
                "Changes in source schema, unit normalization, or portal selection can induce feature drift independently of underlying market changes."
            ),
            "is_synthetic_demo": target_model.training_data_origin in {"synthetic_demo", "synthetic_baseline"} if target_model else True,
        },
    }


def _create_deduplicated_drift_alert(
    db: Session,
    anomaly_type: str,
    severity: str,
    score: float,
    explanation: str,
    evidence: Dict[str, Any],
    city_id: Optional[int],
) -> bool:
    """Creates Anomaly + Notification only if no matching 'open' drift alert already exists."""
    existing = (
        db.query(Anomaly)
        .filter(
            Anomaly.entity_type == "model_drift",
            Anomaly.anomaly_type == anomaly_type,
            Anomaly.status == "open",
            Anomaly.city_id == city_id if city_id is not None else Anomaly.city_id.is_(None),
        )
        .first()
    )
    if existing is not None:
        return False

    anom = Anomaly(
        city_id=city_id,
        locality_id=None,
        entity_type="model_drift",
        entity_id=evidence.get("model_id"),
        anomaly_type=anomaly_type,
        anomaly_category="model_drift",
        severity=severity,
        detector_name="ModelDriftMonitor-v1",
        anomaly_score=round(float(score), 4),
        explanation=explanation,
        evidence_json=evidence,
        status="open",
    )
    db.add(anom)
    db.flush()

    db.add(
        Notification(
            alert_id=None,
            user_id=None,
            title=f"Model Drift Alert ({severity.upper()}): {anomaly_type}",
            message=explanation,
            severity=severity,
            metadata_json={"anomaly_id": anom.id, "entity_type": "model_drift", **evidence},
            is_read=False,
        )
    )
    return True


def run_drift_alert_scan(
    db: Session,
    model_id: Optional[int] = None,
    city_id: Optional[int] = None,
    property_segment: Optional[str] = None,
) -> Dict[str, Any]:
    """Scans drift report and creates deduplicated alerts/notifications only on warning/critical drift."""
    report = evaluate_comprehensive_model_drift(
        db=db,
        model_id=model_id,
        city_id=city_id,
        property_segment=property_segment,
    )
    m_info = report.get("monitored_model") or {}
    m_id = m_info.get("id")
    m_name = m_info.get("model_name") or "MonitoredModel"
    city_name = report["scope"]["city_name"]
    is_synth = report["provenance_and_freshness"]["is_synthetic_demo"]

    alerts_created = 0
    alerts_deduplicated = 0

    candidates: List[Tuple[str, str, float, str, Dict[str, Any]]] = []

    inp = report["input_data_drift"]
    if inp["status"] in {"warning", "critical"}:
        max_psi = max([f["psi"] or 0.0 for f in inp["numerical_features"]] + [0.0])
        candidates.append(
            (
                "input_feature_drift",
                inp["status"],
                max_psi,
                f"Input feature drift ({inp['status']}) on {m_name} ({city_name}): affected features={', '.join(inp['affected_features'])}. [synthetic_demo={is_synth}]",
                {
                    "model_id": m_id,
                    "model_name": m_name,
                    "city_name": city_name,
                    "affected_features": inp["affected_features"],
                    "max_psi": max_psi,
                    "is_synthetic": is_synth,
                },
            )
        )

    pred = report["prediction_drift"]
    if pred["status"] in {"warning", "critical"}:
        candidates.append(
            (
                "prediction_distribution_drift",
                pred["status"],
                float(pred.get("psi") or 0.0),
                f"Prediction drift ({pred['status']}) on {m_name} ({city_name}): mean shift {pred.get('mean_shift_pct')}%, PSI={pred.get('psi')}. [synthetic_demo={is_synth}]",
                {
                    "model_id": m_id,
                    "model_name": m_name,
                    "city_name": city_name,
                    "psi": pred.get("psi"),
                    "mean_shift_pct": pred.get("mean_shift_pct"),
                    "is_synthetic": is_synth,
                },
            )
        )

    perf = report["model_performance_drift"]
    if perf["status"] in {"warning", "critical"}:
        candidates.append(
            (
                "model_performance_degradation",
                perf["status"],
                float(perf.get("rmse_change_pct") or 0.0),
                f"Performance drift ({perf['status']}) on {m_name} ({city_name}): RMSE change={perf.get('rmse_change_pct')}%, Coverage delta={perf.get('interval_coverage_delta_pp')}pp.",
                {
                    "model_id": m_id,
                    "model_name": m_name,
                    "city_name": city_name,
                    "rmse_change_pct": perf.get("rmse_change_pct"),
                    "interval_coverage_delta_pp": perf.get("interval_coverage_delta_pp"),
                    "is_synthetic": is_synth,
                },
            )
        )

    for a_type, sev, score, expl, ev in candidates:
        created = _create_deduplicated_drift_alert(db, a_type, sev, score, expl, ev, city_id=city_id)
        if created:
            alerts_created += 1
        else:
            alerts_deduplicated += 1

    db.commit()
    return {
        "scanned_at": datetime.now(timezone.utc).isoformat(),
        "overall_status": report["overall_status"],
        "alerts_created": alerts_created,
        "alerts_deduplicated": alerts_deduplicated,
        "candidates_evaluated": len(candidates),
    }


def update_drift_alert_status(db: Session, alert_id: int, new_status: str) -> Dict[str, Any]:
    anom = (
        db.query(Anomaly)
        .filter(Anomaly.id == alert_id, Anomaly.entity_type == "model_drift")
        .first()
    )
    if not anom:
        raise ValueError(f"Drift alert id={alert_id} not found.")
    anom.status = new_status
    if new_status in {"reviewed", "dismissed"}:
        notifs = db.query(Notification).filter(Notification.is_read.is_(False)).all()
        for n in notifs:
            meta = n.metadata_json or {}
            if meta.get("anomaly_id") == anom.id:
                n.is_read = True
    db.commit()
    return {
        "id": anom.id,
        "anomaly_type": anom.anomaly_type,
        "severity": anom.severity,
        "status": anom.status,
    }
