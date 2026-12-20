from pathlib import Path
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
import shap
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app.core.config import resolve_artifact_path
from backend.app.db.models import (
    City,
    DataSource,
    Locality,
    ModelEvaluation,
    ModelRegistry,
    Prediction,
    PropertyListing,
    State,
    Transaction,
)
from ml_engine.features.property_features import VALUATION_FEATURE_COLUMNS, build_valuation_dataframe


HUMAN_FEATURE_LABELS = {
    "locality_baseline_psf": "Locality historical price baseline",
    "built_up_area_sqft": "Built-up area (sqft)",
    "carpet_to_builtup_ratio": "Carpet-to-built-up efficiency ratio",
    "property_age_years": "Property age (years)",
    "property_type_code": "Property category",
    "condition_code": "Property condition",
    "floor_ratio": "Relative floor height",
    "total_floors": "Total building floors",
    "bedrooms": "Bedroom count",
    "bathrooms": "Bathroom count",
    "parking_available": "Dedicated parking availability",
    "metro_proximity_km": "Metro proximity (km)",
    "has_lift": "Lift availability",
}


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
                "label": HUMAN_FEATURE_LABELS.get(col, col),
                "value": float(X_row.iloc[0][col]),
                "impact_inr_per_sqft": round(impact, 2),
                "direction": "positive" if impact >= 0 else "negative",
            }
        )
    factors.sort(key=lambda x: abs(x["impact_inr_per_sqft"]), reverse=True)
    return factors[:6]


def _build_explanation_summary(
    factors: List[Dict[str, Any]],
    city_name: str,
    locality_name: str,
    pred_psf: float,
) -> List[str]:
    summary: List[str] = []
    if factors:
        top = factors[0]
        sign = "+" if top["impact_inr_per_sqft"] >= 0 else ""
        summary.append(
            f"Primary statistical driver in the model: '{top['label']}' ({sign}₹{top['impact_inr_per_sqft']:,.0f}/sqft relative to baseline) for {locality_name}, {city_name}."
        )
    if len(factors) >= 2:
        sec = factors[1]
        sign2 = "+" if sec["impact_inr_per_sqft"] >= 0 else ""
        summary.append(
            f"Secondary factor: '{sec['label']}' ({sign2}₹{sec['impact_inr_per_sqft']:,.0f}/sqft), contributing to the ₹{pred_psf:,.0f}/sqft point estimate."
        )
    summary.append(
        "SHAP values represent statistical associations learned from historical data, not causal price effects. This estimate is not a certified appraisal or guaranteed sale price."
    )
    return summary


def _fetch_comparables(db: Session, locality_id: int, property_type: str) -> List[Dict[str, Any]]:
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

    return [
        {
            "record_type": "asking_listing",
            "title": c.title,
            "property_type": c.property_type,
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
            "property_type": t.property_type,
            "price_inr": t.registered_price_inr,
            "built_up_area_sqft": t.built_up_area_sqft,
            "price_per_sqft_inr": t.price_per_sqft_inr,
            "bedrooms": None,
            "date": t.registration_date.isoformat(),
            "data_origin": t.data_origin,
        }
        for t in comp_txns
    ]


def _get_production_valuation_bundle(db: Session):
    prod_model = (
        db.query(ModelRegistry)
        .filter(ModelRegistry.engine_type == "valuation", ModelRegistry.status == "production")
        .order_by(ModelRegistry.trained_at.desc())
        .first()
    )
    if not prod_model:
        raise RuntimeError("No validated production valuation model is available. Run model training first.")
    artifact_path = resolve_artifact_path(prod_model.artifact_path)
    if not artifact_path or not artifact_path.exists():
        raise RuntimeError(f"Model artifact missing at {prod_model.artifact_path}")
    bundle = joblib.load(artifact_path)
    return prod_model, bundle


def get_city_valuation_coverage(db: Session) -> Dict[str, Any]:
    """Reports city-wise data coverage and valuation model availability across all 27 Indian cities."""
    prod_model, bundle = _get_production_valuation_bundle(db)
    trained_city_ids = set(bundle.get("trained_city_ids") or [])
    supported_types = bundle.get("supported_property_types") or ["apartment", "builder_floor", "independent_house", "villa"]
    supported_segments = bundle.get("supported_property_segments") or ["residential"]
    by_city_metrics: Dict[str, Any] = bundle.get("by_city_metrics") or {}

    # Count validated listings & transactions per city
    listing_counts = dict(
        db.query(Locality.city_id, func.count(PropertyListing.id))
        .join(PropertyListing, PropertyListing.locality_id == Locality.id)
        .filter(PropertyListing.validation_status == "validated", PropertyListing.is_duplicate.is_(False))
        .group_by(Locality.city_id)
        .all()
    )
    txn_counts = dict(
        db.query(Locality.city_id, func.count(Transaction.id))
        .join(Transaction, Transaction.locality_id == Locality.id)
        .filter(Transaction.validation_status == "validated")
        .group_by(Locality.city_id)
        .all()
    )

    rows = (
        db.query(City, State)
        .join(State, City.state_id == State.id)
        .order_by(City.is_pilot.desc(), City.data_coverage_score.desc(), City.name.asc())
        .all()
    )
    items: List[Dict[str, Any]] = []
    for c, s in rows:
        l_cnt = int(listing_counts.get(c.id, 0))
        t_cnt = int(txn_counts.get(c.id, 0))
        has_model = c.id in trained_city_ids
        reason = None
        if not has_model:
            if l_cnt == 0:
                reason = f"No validated property listings ingested for {c.name}; valuation withheld."
            else:
                reason = f"Insufficient city training samples ({l_cnt} listings < 30 required); cross-city transfer prohibited."

        items.append(
            {
                "city_id": c.id,
                "city_name": c.name,
                "state_name": s.name,
                "region": c.region,
                "data_availability_status": c.data_availability_status,
                "data_coverage_score": c.data_coverage_score,
                "validated_listings_count": l_cnt,
                "validated_transactions_count": t_cnt,
                "valuation_model_available": has_model,
                "model_name": prod_model.model_name if has_model else None,
                "model_version": prod_model.version if has_model else None,
                "training_data_origin": prod_model.training_data_origin if has_model else None,
                "city_holdout_metrics": by_city_metrics.get(c.name) if has_model else None,
                "unavailable_reason": reason,
            }
        )

    return {
        "active_model": {
            "model_name": prod_model.model_name,
            "algorithm": prod_model.algorithm,
            "version": prod_model.version,
            "training_data_origin": prod_model.training_data_origin,
            "supported_property_types": supported_types,
            "supported_property_segments": supported_segments,
            "observation_date_range": bundle.get("observation_date_range"),
        },
        "modeled_city_count": len(trained_city_ids),
        "total_cities": len(items),
        "cities": items,
    }


def estimate_property_valuation(db: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Runs city-aware Engine A inference. Refuses to transfer NCR model weights to
    unmodeled cities or unsupported property types/segments.
    """
    prod_model, bundle = _get_production_valuation_bundle(db)
    estimator = bundle["estimator"]
    loc_map: Dict[int, float] = bundle["locality_baseline_map"]
    global_med: float = bundle["global_median_psf"]
    trained_city_ids = set(bundle.get("trained_city_ids") or [])
    supported_types = set(bundle.get("supported_property_types") or ["apartment", "builder_floor", "independent_house", "villa"])
    supported_segments = set(bundle.get("supported_property_segments") or ["residential"])
    by_city_metrics: Dict[str, Any] = bundle.get("by_city_metrics") or {}
    by_type_metrics: Dict[str, Any] = bundle.get("by_property_type_metrics") or {}

    req_city_id = payload.get("city_id")
    locality_id = payload.get("locality_id")
    property_type = str(payload.get("property_type", "apartment")).lower()
    property_segment = str(payload.get("property_segment", "residential")).lower()

    locality: Optional[Locality] = None
    city: Optional[City] = None

    if locality_id is not None:
        locality = db.query(Locality).filter(Locality.id == int(locality_id)).first()
        if not locality:
            raise ValueError(f"Unknown locality_id={locality_id}")
        city = db.query(City).filter(City.id == locality.city_id).first()
        if req_city_id is not None and int(req_city_id) != locality.city_id:
            raise ValueError("Selected locality does not belong to the selected city.")
    elif req_city_id is not None:
        city = db.query(City).filter(City.id == int(req_city_id)).first()
        if not city:
            raise ValueError(f"Unknown city_id={req_city_id}")
    else:
        raise ValueError("Provide either city_id or locality_id.")

    state = db.query(State).filter(State.id == city.state_id).first() if city else None
    city_name = city.name if city else "Unknown"
    locality_name = locality.name if locality else "City-wide"

    built_up = float(payload["built_up_area_sqft"])
    carpet = payload.get("carpet_area_sqft")
    if carpet is not None and float(carpet) > built_up:
        raise ValueError("Carpet area cannot exceed built-up area.")

    source_ids = bundle.get("source_ids") or []
    sources = db.query(DataSource).filter(DataSource.id.in_(source_ids)).all() if source_ids else []
    source_list = [
        {"name": s.name, "slug": s.slug, "connection_status": s.connection_status}
        for s in sources
    ]

    latest_eval = (
        db.query(ModelEvaluation)
        .filter(ModelEvaluation.model_id == prod_model.id)
        .order_by(ModelEvaluation.evaluated_at.desc())
        .first()
    )

    def _unavailable_response(reason: str) -> Dict[str, Any]:
        comparables = _fetch_comparables(db, locality.id, property_type) if locality else []
        return {
            "valuation_status": "unavailable",
            "unavailable_reason": reason,
            "city_model_available": bool(city and city.id in trained_city_ids),
            "city": city_name,
            "state": state.name if state else None,
            "locality": locality.name if locality else None,
            "property_type": property_type,
            "property_segment": property_segment,
            "estimated_value_inr": None,
            "estimated_price_per_sqft_inr": None,
            "prediction_interval_inr": None,
            "data_sufficiency_status": "insufficient_data",
            "data_coverage_score": locality.data_coverage_score if locality else (city.data_coverage_score if city else 0.0),
            "data_availability_status": locality.data_availability_status if locality else (city.data_availability_status if city else "data_collection_pending"),
            "model_info": {
                "model_name": prod_model.model_name,
                "algorithm": prod_model.algorithm,
                "version": prod_model.version,
                "trained_at": prod_model.trained_at.isoformat(),
                "training_data_origin": prod_model.training_data_origin,
                "holdout_mape_pct": latest_eval.mape if latest_eval else None,
                "holdout_r2": latest_eval.r2_score if latest_eval else None,
                "supported_property_types": sorted(supported_types),
                "supported_property_segments": sorted(supported_segments),
            },
            "city_validation_metrics": by_city_metrics.get(city_name),
            "segment_validation_metrics": by_type_metrics.get(f"{property_segment}:{property_type}"),
            "contributing_factors": [],
            "explanation_summary": [reason],
            "comparable_observations": comparables,
            "data_sources": source_list,
            "observation_date_range": bundle.get("observation_date_range"),
            "data_quality_warnings": [reason],
            "is_simulated_estimate": False,
        }

    # Strict City-Aware Gate: Do NOT transfer pricing models to unmodeled cities
    if not city or (trained_city_ids and city.id not in trained_city_ids):
        return _unavailable_response(
            f"Valuation unavailable for {city_name}: no city-validated valuation model or sufficient listing dataset exists for {city_name}. PROPHECY AI does not transfer pricing weights from Delhi NCR to unmodeled cities."
        )

    if locality is None:
        return _unavailable_response(
            f"Select a specific locality inside {city_name} to run property valuation."
        )

    # Strict Property Segment & Type Gate
    if property_segment not in supported_segments:
        return _unavailable_response(
            f"Valuation unavailable for segment '{property_segment}': trained model supports {sorted(supported_segments)} only."
        )
    if property_type not in supported_types:
        return _unavailable_response(
            f"Valuation unavailable for property type '{property_type}': trained model supports {sorted(supported_types)} only."
        )

    warnings: List[str] = []
    if locality.id not in loc_map:
        return _unavailable_response(
            f"Locality '{locality.name}' in {city_name} lacked sufficient training records for validated locality calibration."
        )
    if prod_model.training_data_origin == "synthetic_demo":
        warnings.append(
            "Model trained on clearly labeled synthetic_demo Delhi NCR records; output is a demonstration estimate, not a certified appraisal or guaranteed sale price."
        )
    if locality.data_coverage_score < 0.5:
        warnings.append(
            f"Low geographic data coverage ({locality.data_coverage_score:.0%}) for {locality.name}; uncertainty is elevated."
        )

    row_input = {
        "locality_id": locality.id,
        "built_up_area_sqft": built_up,
        "carpet_area_sqft": carpet,
        "bedrooms": payload.get("bedrooms") or 3,
        "bathrooms": payload.get("bathrooms") or 2,
        "property_age_years": payload.get("property_age_years", 0.0),
        "floor_number": payload.get("floor_number", 1),
        "total_floors": payload.get("total_floors", 4),
        "parking_available": payload.get("parking_available", True),
        "condition": payload.get("condition", "good"),
        "property_type": property_type,
        "amenities_json": payload.get("amenities", {}),
    }

    X_row = build_valuation_dataframe([row_input], loc_map, global_med)
    pred_psf = max(1200.0, float(estimator.predict(X_row)[0]))

    q_low = float(bundle.get("q_low_psf", -pred_psf * 0.10))
    q_high = float(bundle.get("q_high_psf", pred_psf * 0.10))
    lower_psf = max(1000.0, pred_psf + q_low)
    upper_psf = max(lower_psf + 200.0, pred_psf + q_high)

    estimated_value = round(pred_psf * built_up, 2)
    lower_bound = round(lower_psf * built_up, 2)
    upper_bound = round(upper_psf * built_up, 2)

    factors = _compute_feature_contributions(estimator, X_row, loc_map.get(locality.id, global_med))
    explanation_summary = _build_explanation_summary(factors, city_name, locality_name, pred_psf)
    comparables = _fetch_comparables(db, locality.id, property_type)

    city_metrics = by_city_metrics.get(city_name)
    seg_metrics = by_type_metrics.get(f"{property_segment}:{property_type}")

    # Persist prediction audit record
    db.add(
        Prediction(
            model_id=prod_model.id,
            prediction_type="valuation",
            city_id=locality.city_id,
            locality_id=locality.id,
            property_category=property_type,
            predicted_value=estimated_value,
            lower_bound=lower_bound,
            upper_bound=upper_bound,
            confidence_level=0.80,
            data_sufficiency_status="sufficient" if locality.data_coverage_score >= 0.5 else "limited",
            limitations="; ".join(warnings),
            explanation_json={"top_factors": factors, "summary": explanation_summary},
            is_simulated=(prod_model.training_data_origin == "synthetic_demo"),
        )
    )
    db.commit()

    return {
        "valuation_status": "available",
        "unavailable_reason": None,
        "city_model_available": True,
        "city": city_name,
        "state": state.name if state else None,
        "locality": locality.name,
        "property_type": property_type,
        "property_segment": property_segment,
        "estimated_value_inr": estimated_value,
        "estimated_price_per_sqft_inr": round(pred_psf, 2),
        "prediction_interval_inr": {"lower": lower_bound, "upper": upper_bound, "confidence_level": 0.80},
        "data_sufficiency_status": "sufficient" if locality.data_coverage_score >= 0.5 else "limited",
        "data_coverage_score": locality.data_coverage_score,
        "data_availability_status": locality.data_availability_status,
        "model_info": {
            "model_name": prod_model.model_name,
            "algorithm": prod_model.algorithm,
            "version": prod_model.version,
            "trained_at": prod_model.trained_at.isoformat(),
            "training_data_origin": prod_model.training_data_origin,
            "holdout_mae_psf": latest_eval.mae if latest_eval else None,
            "holdout_rmse_psf": latest_eval.rmse if latest_eval else None,
            "holdout_mape_pct": latest_eval.mape if latest_eval else None,
            "holdout_r2": latest_eval.r2_score if latest_eval else None,
            "supported_property_types": sorted(supported_types),
            "supported_property_segments": sorted(supported_segments),
        },
        "city_validation_metrics": city_metrics,
        "segment_validation_metrics": seg_metrics,
        "contributing_factors": factors,
        "explanation_summary": explanation_summary,
        "comparable_observations": comparables,
        "data_sources": source_list,
        "observation_date_range": bundle.get("observation_date_range"),
        "data_quality_warnings": warnings,
        "is_simulated_estimate": prod_model.training_data_origin == "synthetic_demo",
    }
