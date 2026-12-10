from pathlib import Path
from typing import Any, Dict, List

import joblib
import numpy as np
import shap
from sqlalchemy.orm import Session

from backend.app.db.models import Locality, ModelEvaluation, ModelRegistry, Prediction, PropertyListing, Transaction
from ml_engine.features.property_features import VALUATION_FEATURE_COLUMNS, build_valuation_dataframe


def _compute_feature_contributions(
    estimator: Any,
    X_row,
    locality_baseline_psf: float,
) -> List[Dict[str, Any]]:
    """Computes SHAP or linear feature contributions in INR/sqft."""
    feature_names = VALUATION_FEATURE_COLUMNS
    shap_vals = None
    try:
        if hasattr(estimator, "named_steps"):
            # Ridge pipeline
            scaler = estimator.named_steps["scaler"]
            model = estimator.named_steps["model"]
            X_scaled = scaler.transform(X_row)
            explainer = shap.LinearExplainer(model, X_scaled)
            shap_vals = explainer.shap_values(X_scaled)[0]
        else:
            explainer = shap.TreeExplainer(estimator)
            vals = explainer.shap_values(X_row)
            shap_vals = vals[0] if isinstance(vals, list) or vals.ndim > 1 else vals
    except Exception:
        # Deterministic sensitivity fallback if SHAP explainer unsupported for an estimator
        base_pred = float(estimator.predict(X_row)[0])
        shap_vals = []
        for col in feature_names:
            perturbed = X_row.copy()
            if col == "locality_baseline_psf":
                perturbed[col] = locality_baseline_psf * 0.9
            else:
                perturbed[col] = 0.0
            diff = base_pred - float(estimator.predict(perturbed)[0])
            shap_vals.append(diff)
        shap_vals = np.array(shap_vals)

    factors: List[Dict[str, Any]] = []
    for idx, col in enumerate(feature_names):
        impact = float(shap_vals[idx])
        factors.append(
            {
                "feature": col,
                "value": float(X_row.iloc[0][col]),
                "impact_inr_per_sqft": round(impact, 2),
                "direction": "positive" if impact >= 0 else "negative",
            }
        )
    factors.sort(key=lambda x: abs(x["impact_inr_per_sqft"]), reverse=True)
    return factors[:6]


def estimate_property_valuation(db: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Runs Engine A inference using the active validated production valuation model,
    returning point estimate, conformal interval, SHAP drivers, comparable observations,
    and explicit data-quality/synthetic disclosures.
    """
    prod_model = (
        db.query(ModelRegistry)
        .filter(ModelRegistry.engine_type == "valuation", ModelRegistry.status == "production")
        .order_by(ModelRegistry.trained_at.desc())
        .first()
    )
    if not prod_model:
        raise RuntimeError("No validated production valuation model is available. Run model training first.")

    artifact_path = Path(prod_model.artifact_path)
    if not artifact_path.exists():
        raise RuntimeError(f"Model artifact missing at {artifact_path}")

    bundle = joblib.load(artifact_path)
    estimator = bundle["estimator"]
    loc_map: Dict[int, float] = bundle["locality_baseline_map"]
    global_med: float = bundle["global_median_psf"]

    locality_id = int(payload["locality_id"])
    locality = db.query(Locality).filter(Locality.id == locality_id).first()
    if not locality:
        raise ValueError(f"Unknown locality_id={locality_id}")

    built_up = float(payload["built_up_area_sqft"])
    carpet = payload.get("carpet_area_sqft")
    warnings: List[str] = []

    if carpet is not None and float(carpet) > built_up:
        raise ValueError("Carpet area cannot exceed built-up area.")
    if locality_id not in loc_map:
        warnings.append(
            f"Locality '{locality.name}' had sparse training samples; falling back to locality/global baseline INR/sqft."
        )
        loc_map = {**loc_map, locality_id: float(locality.median_price_sqft_inr or global_med)}
    if prod_model.training_data_origin == "synthetic_demo":
        warnings.append(
            "Model trained on clearly labeled synthetic_demo Delhi NCR records; output is a demonstration estimate, not a certified appraisal."
        )
    if locality.data_coverage_score < 0.5:
        warnings.append(
            f"Low geographic data coverage ({locality.data_coverage_score:.0%}) for {locality.name}; uncertainty is elevated."
        )

    row_input = {
        "locality_id": locality_id,
        "built_up_area_sqft": built_up,
        "carpet_area_sqft": carpet,
        "bedrooms": payload["bedrooms"],
        "bathrooms": payload["bathrooms"],
        "property_age_years": payload.get("property_age_years", 0.0),
        "floor_number": payload.get("floor_number", 1),
        "total_floors": payload.get("total_floors", 4),
        "parking_available": payload.get("parking_available", True),
        "condition": payload.get("condition", "good"),
        "property_type": payload.get("property_type", "apartment"),
        "amenities_json": payload.get("amenities", {}),
    }

    X_row = build_valuation_dataframe([row_input], loc_map, global_med)
    pred_psf = float(estimator.predict(X_row)[0])
    pred_psf = max(1200.0, pred_psf)

    q_low = float(bundle.get("q_low_psf", -pred_psf * 0.10))
    q_high = float(bundle.get("q_high_psf", pred_psf * 0.10))
    lower_psf = max(1000.0, pred_psf + q_low)
    upper_psf = max(lower_psf + 200.0, pred_psf + q_high)

    estimated_value = round(pred_psf * built_up, 2)
    lower_bound = round(lower_psf * built_up, 2)
    upper_bound = round(upper_psf * built_up, 2)

    factors = _compute_feature_contributions(estimator, X_row, loc_map.get(locality_id, global_med))

    # Fetch comparable listings & registered transactions separately
    comp_listings = (
        db.query(PropertyListing)
        .filter(
            PropertyListing.locality_id == locality_id,
            PropertyListing.validation_status == "validated",
            PropertyListing.is_duplicate.is_(False),
        )
        .order_by(PropertyListing.event_timestamp.desc())
        .limit(4)
        .all()
    )
    comp_txns = (
        db.query(Transaction)
        .filter(Transaction.locality_id == locality_id, Transaction.validation_status == "validated")
        .order_by(Transaction.registration_date.desc())
        .limit(3)
        .all()
    )

    comparables: List[Dict[str, Any]] = [
        {
            "record_type": "asking_listing",
            "title": c.title,
            "price_inr": c.asking_price_inr,
            "built_up_area_sqft": c.built_up_area_sqft,
            "price_per_sqft_inr": c.price_per_sqft_inr,
            "bedrooms": c.bedrooms,
            "date": c.event_timestamp.date().isoformat(),
            "data_origin": c.data_origin,
        }
        for c in comp_listings
    ] + [
        {
            "record_type": "registered_transaction",
            "title": f"Registered {t.property_type.replace('_', ' ').title()}",
            "price_inr": t.registered_price_inr,
            "built_up_area_sqft": t.built_up_area_sqft,
            "price_per_sqft_inr": t.price_per_sqft_inr,
            "bedrooms": None,
            "date": t.registration_date.isoformat(),
            "data_origin": t.data_origin,
        }
        for t in comp_txns
    ]

    latest_eval = (
        db.query(ModelEvaluation)
        .filter(ModelEvaluation.model_id == prod_model.id)
        .order_by(ModelEvaluation.evaluated_at.desc())
        .first()
    )

    # Persist prediction audit record
    db.add(
        Prediction(
            model_id=prod_model.id,
            prediction_type="valuation",
            city_id=locality.city_id,
            locality_id=locality.id,
            property_category=row_input["property_type"],
            predicted_value=estimated_value,
            lower_bound=lower_bound,
            upper_bound=upper_bound,
            confidence_level=0.80,
            data_sufficiency_status="sufficient" if locality.data_coverage_score >= 0.5 else "limited",
            limitations="; ".join(warnings),
            explanation_json={"top_factors": factors},
            is_simulated=(prod_model.training_data_origin == "synthetic_demo"),
        )
    )
    db.commit()

    return {
        "estimated_value_inr": estimated_value,
        "estimated_price_per_sqft_inr": round(pred_psf, 2),
        "prediction_interval_inr": {"lower": lower_bound, "upper": upper_bound, "confidence_level": 0.80},
        "model_info": {
            "model_name": prod_model.model_name,
            "algorithm": prod_model.algorithm,
            "version": prod_model.version,
            "trained_at": prod_model.trained_at.isoformat(),
            "training_data_origin": prod_model.training_data_origin,
            "holdout_mape_pct": latest_eval.mape if latest_eval else None,
            "holdout_r2": latest_eval.r2_score if latest_eval else None,
        },
        "contributing_factors": factors,
        "comparable_observations": comparables,
        "data_quality_warnings": warnings,
        "is_simulated_estimate": prod_model.training_data_origin == "synthetic_demo",
    }
