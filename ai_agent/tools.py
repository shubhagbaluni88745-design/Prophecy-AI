from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.core.security import sanitize_untrusted_document
from backend.app.db.models import (
    Anomaly,
    City,
    DataSource,
    InfrastructureProject,
    Locality,
    MarketIndex,
    MarketObservation,
    ModelEvaluation,
    ModelRegistry,
    NewsArticle,
)
from ml_engine.forecasting.forecaster import generate_market_forecast
from ml_engine.valuation.predictor import estimate_property_valuation


def tool_retrieve_market_observations(
    db: Session,
    city_name: Optional[str] = None,
    locality_name: Optional[str] = None,
    property_category: str = "apartment",
    limit: int = 12,
) -> Dict[str, Any]:
    q = db.query(MarketObservation, Locality, City).join(
        Locality, MarketObservation.locality_id == Locality.id
    ).join(City, MarketObservation.city_id == City.id).filter(
        MarketObservation.property_category == property_category
    )
    if locality_name:
        q = q.filter(Locality.name.ilike(f"%{locality_name}%"))
    if city_name:
        q = q.filter(City.name.ilike(f"%{city_name}%"))

    rows = q.order_by(desc(MarketObservation.period_date)).limit(limit).all()
    records = [
        {
            "city": c.name,
            "locality": l.name,
            "observation_type": o.observation_type,
            "period_date": o.period_date.isoformat(),
            "median_price_sqft_inr": o.median_price_sqft_inr,
            "yoy_change_pct": o.yoy_change_pct,
            "qoq_change_pct": o.qoq_change_pct,
            "listing_count": o.listing_count,
            "transaction_count": o.transaction_count,
            "data_origin": o.data_origin,
            "is_synthetic": o.is_synthetic,
        }
        for o, l, c in rows
    ]
    return {"count": len(records), "observations": records}


def tool_retrieve_official_housing_indices(db: Session, city_name: Optional[str] = None) -> Dict[str, Any]:
    q = db.query(MarketIndex).outerjoin(City, MarketIndex.city_id == City.id)
    if city_name:
        q = q.filter(City.name.ilike(f"%{city_name}%"))
    rows = q.order_by(desc(MarketIndex.period_date)).limit(12).all()
    official_sources = db.query(DataSource).filter(
        DataSource.slug.in_(["rbi_dbie", "nhb_residex", "mospi"])
    ).all()
    return {
        "index_records": [
            {
                "index_name": r.index_name,
                "series": r.index_series,
                "period_date": r.period_date.isoformat(),
                "index_value": r.index_value,
                "yoy_change_pct": r.yoy_change_pct,
                "is_synthetic": r.is_synthetic,
                "data_origin": r.data_origin,
            }
            for r in rows
        ],
        "official_source_statuses": [
            {"name": s.name, "status": s.connection_status, "note": s.last_error}
            for s in official_sources
        ],
    }


def tool_retrieve_locality_information(db: Session, locality_name: str) -> Dict[str, Any]:
    loc = db.query(Locality).filter(Locality.name.ilike(f"%{locality_name}%")).first()
    if not loc:
        return {"found": False, "message": f"Locality '{locality_name}' not found in geographical database."}
    city = db.query(City).filter(City.id == loc.city_id).first()
    infra = db.query(InfrastructureProject).filter(
        (InfrastructureProject.locality_id == loc.id) | (InfrastructureProject.city_id == loc.city_id)
    ).all()
    anomalies = db.query(Anomaly).filter(Anomaly.locality_id == loc.id).order_by(desc(Anomaly.detected_at)).limit(5).all()
    return {
        "found": True,
        "locality": {
            "id": loc.id,
            "name": loc.name,
            "city": city.name if city else None,
            "zone": loc.zone,
            "pin_code": loc.pin_code,
            "latitude": loc.latitude,
            "longitude": loc.longitude,
            "median_price_sqft_inr": loc.median_price_sqft_inr,
            "data_availability_status": loc.data_availability_status,
            "data_coverage_score": loc.data_coverage_score,
        },
        "infrastructure_projects": [
            {
                "name": p.name,
                "category": p.category,
                "status": p.status,
                "expected_completion_year": p.expected_completion_year,
                "verification_status": p.verification_status,
                "source_url": p.source_url,
            }
            for p in infra
        ],
        "recent_anomalies": [
            {
                "anomaly_type": a.anomaly_type,
                "category": a.anomaly_category,
                "severity": a.severity,
                "explanation": a.explanation,
            }
            for a in anomalies
        ],
    }


def tool_estimate_property_valuation(
    db: Session,
    locality_name: str,
    built_up_area_sqft: float = 1500.0,
    bedrooms: int = 3,
    bathrooms: int = 2,
    property_type: str = "apartment",
    property_age_years: float = 3.0,
) -> Dict[str, Any]:
    loc = db.query(Locality).filter(Locality.name.ilike(f"%{locality_name}%")).first()
    if not loc:
        return {"error": f"Locality '{locality_name}' not found for valuation."}
    return estimate_property_valuation(
        db,
        {
            "locality_id": loc.id,
            "property_type": property_type,
            "built_up_area_sqft": built_up_area_sqft,
            "bedrooms": bedrooms,
            "bathrooms": bathrooms,
            "property_age_years": property_age_years,
            "floor_number": 4,
            "total_floors": 14,
            "parking_available": True,
            "condition": "good",
        },
    )


def tool_retrieve_validated_forecasts(
    db: Session,
    locality_name: Optional[str] = None,
    city_name: Optional[str] = None,
    horizon_months: int = 12,
) -> Dict[str, Any]:
    loc_id = None
    city_id = None
    if locality_name:
        loc = db.query(Locality).filter(Locality.name.ilike(f"%{locality_name}%")).first()
        if loc:
            loc_id = loc.id
    if not loc_id and city_name:
        c = db.query(City).filter(City.name.ilike(f"%{city_name}%")).first()
        if c:
            city_id = c.id
    if not loc_id and not city_id:
        # Default to pilot NCR city Noida if no specific geography given
        c = db.query(City).filter(City.name == "Noida").first()
        city_id = c.id if c else None
    if not loc_id and not city_id:
        return {"error": "No matching geography found for forecast."}
    return generate_market_forecast(db, city_id=city_id, locality_id=loc_id, horizon_months=horizon_months)


def tool_search_verified_news(db: Session, query_text: Optional[str] = None, limit: int = 6) -> Dict[str, Any]:
    q = db.query(NewsArticle).order_by(desc(NewsArticle.retrieved_at))
    if query_text:
        q = q.filter(
            NewsArticle.headline.ilike(f"%{query_text}%")
            | NewsArticle.location.ilike(f"%{query_text}%")
            | NewsArticle.category.ilike(f"%{query_text}%")
        )
    articles = q.limit(limit).all()
    return {
        "count": len(articles),
        "articles": [
            {
                "headline": sanitize_untrusted_document(a.headline, 300),
                "original_source": a.original_source,
                "location": a.location,
                "category": a.category,
                "published_at": a.published_at.isoformat() if a.published_at else None,
                "retrieved_at": a.retrieved_at.isoformat(),
                "source_url": a.source_url,
                "verification_status": a.verification_status,
            }
            for a in articles
        ],
    }


def tool_compare_localities(db: Session, locality_a: str, locality_b: str) -> Dict[str, Any]:
    def _latest_metrics(name: str) -> Optional[Dict[str, Any]]:
        loc = db.query(Locality).filter(Locality.name.ilike(f"%{name}%")).first()
        if not loc:
            return None
        city = db.query(City).filter(City.id == loc.city_id).first()
        ask = (
            db.query(MarketObservation)
            .filter(
                MarketObservation.locality_id == loc.id,
                MarketObservation.property_category == "apartment",
                MarketObservation.observation_type == "asking_price",
            )
            .order_by(desc(MarketObservation.period_date))
            .first()
        )
        reg = (
            db.query(MarketObservation)
            .filter(
                MarketObservation.locality_id == loc.id,
                MarketObservation.property_category == "apartment",
                MarketObservation.observation_type == "registered_transaction",
            )
            .order_by(desc(MarketObservation.period_date))
            .first()
        )
        return {
            "locality": loc.name,
            "city": city.name if city else None,
            "data_coverage_score": loc.data_coverage_score,
            "latest_asking_psf_inr": ask.median_price_sqft_inr if ask else loc.median_price_sqft_inr,
            "asking_yoy_pct": ask.yoy_change_pct if ask else None,
            "latest_registered_psf_inr": reg.median_price_sqft_inr if reg else None,
            "data_origin": ask.data_origin if ask else loc.data_availability_status,
        }

    return {"locality_a": _latest_metrics(locality_a), "locality_b": _latest_metrics(locality_b)}


def tool_check_data_freshness(db: Session) -> Dict[str, Any]:
    sources = db.query(DataSource).all()
    latest_obs = db.query(MarketObservation).order_by(desc(MarketObservation.collection_timestamp)).first()
    return {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "latest_observation_collected_at": latest_obs.collection_timestamp.isoformat() if latest_obs else None,
        "latest_observation_origin": latest_obs.data_origin if latest_obs else None,
        "sources": [
            {
                "slug": s.slug,
                "name": s.name,
                "status": s.connection_status,
                "last_checked_at": s.last_checked_at.isoformat() if s.last_checked_at else None,
                "last_success_at": s.last_success_at.isoformat() if s.last_success_at else None,
                "last_error": s.last_error,
            }
            for s in sources
        ],
    }


def tool_retrieve_model_evaluation_metrics(db: Session) -> Dict[str, Any]:
    models = db.query(ModelRegistry).order_by(desc(ModelRegistry.trained_at)).all()
    output: List[Dict[str, Any]] = []
    for m in models:
        ev = (
            db.query(ModelEvaluation)
            .filter(ModelEvaluation.model_id == m.id)
            .order_by(desc(ModelEvaluation.evaluated_at))
            .first()
        )
        output.append(
            {
                "model_name": m.model_name,
                "engine_type": m.engine_type,
                "algorithm": m.algorithm,
                "version": m.version,
                "status": m.status,
                "training_data_origin": m.training_data_origin,
                "mae": ev.mae if ev else None,
                "rmse": ev.rmse if ev else None,
                "mape": ev.mape if ev else None,
                "r2_score": ev.r2_score if ev else None,
                "validation_passed": ev.validation_passed if ev else False,
                "drift_status": ev.model_drift_status if ev else "unknown",
            }
        )
    return {"models": output}


def tool_generate_market_report(db: Session, city_name: str = "Noida") -> Dict[str, Any]:
    obs = tool_retrieve_market_observations(db, city_name=city_name, limit=8)
    fc = tool_retrieve_validated_forecasts(db, city_name=city_name, horizon_months=12)
    freshness = tool_check_data_freshness(db)
    models = tool_retrieve_model_evaluation_metrics(db)
    return {
        "report_geography": city_name,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "recent_observations": obs,
        "forecast_12m": {
            "data_sufficiency_status": fc.get("data_sufficiency_status"),
            "is_simulated_forecast": fc.get("is_simulated_forecast"),
            "validation": fc.get("validation"),
            "terminal_forecast": fc["forecast"][-1] if fc.get("forecast") else None,
        },
        "data_freshness": freshness,
        "active_models": [m for m in models["models"] if m["status"] in {"production", "validated"}],
    }
