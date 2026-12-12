from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple, Type

from pydantic import BaseModel, ValidationError
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from ai_agent.schemas import (
    CityLocalitySearchInput,
    CompareGeographiesInput,
    CompareLocalitiesInput,
    DataTrustToolInput,
    ForecastToolInput,
    InfraNewsSearchInput,
    InvestmentYieldToolInput,
    LocalityInfoInput,
    MarketObservationsInput,
    MarketReportToolInput,
    OfficialIndicesInput,
    OpsDriftInput,
    OpsEventDetailInput,
    OpsEventStatusInput,
    OpsExecutionDetailInput,
    OpsJobHistoryInput,
    OpsPeriodComparisonInput,
    OpsWorkflowRunInput,
    PropertyValuationToolInput,
    ScenarioToolInput,
    SurveillanceIntelligenceInput,
)
from ai_agent.ops_tools import (
    tool_get_automation_execution_details,
    tool_get_automation_health,
    tool_get_automation_job_history,
    tool_get_city_model_coverage,
    tool_get_data_source_health,
    tool_get_event_details,
    tool_get_event_processing_status,
    tool_get_model_drift_report,
    tool_get_notification_delivery_status,
    tool_get_operational_period_comparison,
    tool_get_quarantine_summary,
    tool_get_workflow_execution_details,
)
from backend.app.core.security import redact_sensitive_strings, sanitize_untrusted_document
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
    State,
)
from backend.app.services.investment import (
    analyze_property_investment,
    get_locality_investment_context,
)
from data_engine.pipeline.trust_report import compute_data_trust_and_provenance_report
from ml_engine.forecasting.forecaster import generate_market_forecast, get_city_forecast_coverage
from ml_engine.simulation.scenario_engine import run_market_scenario_simulation
from ml_engine.surveillance.intelligence import build_surveillance_intelligence
from ml_engine.valuation.predictor import estimate_property_valuation


def _sanitize_arg_value(val: Any) -> Any:
    if isinstance(val, str):
        return sanitize_untrusted_document(val, max_len=150)
    return val


def tool_search_cities_and_localities(
    db: Session,
    query: Optional[str] = None,
    city_name: Optional[str] = None,
    state_name: Optional[str] = None,
    limit: int = 15,
) -> Dict[str, Any]:
    validated = CityLocalitySearchInput(
        query=_sanitize_arg_value(query),
        city_name=_sanitize_arg_value(city_name),
        state_name=_sanitize_arg_value(state_name),
        limit=limit,
    )
    loc_counts = dict(db.query(Locality.city_id, func.count(Locality.id)).group_by(Locality.city_id).all())
    city_q = db.query(City, State).join(State, City.state_id == State.id)
    if validated.city_name:
        city_q = city_q.filter(City.name.ilike(f"%{validated.city_name}%"))
    matched_state_obj: Optional[State] = None
    if validated.state_name:
        st_key = validated.state_name.strip().lower()
        code_aliases = {"ut": "UK", "od": "OR", "tg": "TS", "ct": "CG", "dh": "DN", "dd": "DN"}
        target_code = code_aliases.get(st_key, st_key.upper())
        matched_state_obj = (
            db.query(State)
            .filter((func.lower(State.name) == st_key) | (func.upper(State.code) == target_code))
            .first()
        )
        if matched_state_obj:
            city_q = city_q.filter(City.state_id == matched_state_obj.id)
        else:
            city_q = city_q.filter(State.name.ilike(f"%{validated.state_name}%"))
    if validated.query:
        city_q = city_q.filter(
            City.name.ilike(f"%{validated.query}%")
            | State.name.ilike(f"%{validated.query}%")
            | City.region.ilike(f"%{validated.query}%")
            | City.city_group.ilike(f"%{validated.query}%")
            | City.district_name.ilike(f"%{validated.query}%")
            | City.metropolitan_region.ilike(f"%{validated.query}%")
            | State.capital.ilike(f"%{validated.query}%")
        )
    city_rows = (
        city_q.order_by(City.is_pilot.desc(), City.data_coverage_score.desc(), City.name.asc())
        .limit(validated.limit)
        .all()
    )

    loc_q = db.query(Locality, City).join(City, Locality.city_id == City.id)
    if matched_state_obj:
        loc_q = loc_q.filter(City.state_id == matched_state_obj.id)
    if validated.city_name:
        loc_q = loc_q.filter(City.name.ilike(f"%{validated.city_name}%"))
    if validated.query:
        loc_q = loc_q.filter(
            Locality.name.ilike(f"%{validated.query}%")
            | Locality.pin_code.ilike(f"%{validated.query}%")
            | City.name.ilike(f"%{validated.query}%")
        )
    loc_rows = loc_q.order_by(Locality.data_coverage_score.desc(), Locality.name.asc()).limit(validated.limit).all()

    total_cities = db.query(func.count(City.id)).scalar() or 0
    forecast_ready = db.query(func.count(City.id)).filter(City.forecast_available.is_(True)).scalar() or 0
    return {
        "platform_city_totals": {"total_cities": total_cities, "forecast_ready_cities": forecast_ready},
        "matching_cities": [
            {
                "city_id": c.id,
                "name": c.name,
                "state": s.name,
                "region": c.region,
                "city_group": c.city_group,
                "data_availability_status": c.data_availability_status,
                "data_coverage_score": c.data_coverage_score,
                "forecast_available": bool(c.forecast_available),
                "locality_count": loc_counts.get(c.id, 0),
                "last_data_update_at": c.last_data_update_at.isoformat() if c.last_data_update_at else None,
            }
            for c, s in city_rows
        ],
        "matching_localities": [
            {
                "locality_id": l.id,
                "name": l.name,
                "city": c.name,
                "pin_code": l.pin_code,
                "zone": l.zone,
                "median_price_sqft_inr": l.median_price_sqft_inr,
                "data_availability_status": l.data_availability_status,
                "data_coverage_score": l.data_coverage_score,
            }
            for l, c in loc_rows
        ],
    }


def tool_retrieve_market_observations(
    db: Session,
    city_name: Optional[str] = None,
    locality_name: Optional[str] = None,
    property_category: str = "apartment",
    property_segment: str = "residential",
    limit: int = 12,
) -> Dict[str, Any]:
    validated = MarketObservationsInput(
        city_name=_sanitize_arg_value(city_name),
        locality_name=_sanitize_arg_value(locality_name),
        property_category=property_category,
        property_segment=property_segment,
        limit=limit,
    )
    q = (
        db.query(MarketObservation, Locality, City)
        .join(Locality, MarketObservation.locality_id == Locality.id)
        .join(City, MarketObservation.city_id == City.id)
        .filter(
            MarketObservation.property_category == validated.property_category,
            MarketObservation.property_segment == validated.property_segment,
        )
    )
    if validated.locality_name:
        q = q.filter(Locality.name.ilike(f"%{validated.locality_name}%"))
    if validated.city_name:
        q = q.filter(City.name.ilike(f"%{validated.city_name}%"))

    rows = q.order_by(desc(MarketObservation.period_date)).limit(validated.limit).all()
    records = [
        {
            "city": c.name,
            "locality": l.name,
            "observation_type": o.observation_type,
            "property_segment": o.property_segment,
            "property_category": o.property_category,
            "period_date": o.period_date.isoformat(),
            "median_price_sqft_inr": o.median_price_sqft_inr,
            "yoy_change_pct": o.yoy_change_pct,
            "qoq_change_pct": o.qoq_change_pct,
            "listing_count": o.listing_count,
            "transaction_count": o.transaction_count,
            "data_origin": o.data_origin,
            "is_synthetic": o.is_synthetic,
            "collection_timestamp": o.collection_timestamp.isoformat() if o.collection_timestamp else None,
        }
        for o, l, c in rows
    ]
    return {"count": len(records), "observations": records}


def tool_retrieve_official_housing_indices(db: Session, city_name: Optional[str] = None) -> Dict[str, Any]:
    validated = OfficialIndicesInput(city_name=_sanitize_arg_value(city_name))
    q = db.query(MarketIndex).outerjoin(City, MarketIndex.city_id == City.id)
    if validated.city_name:
        q = q.filter(City.name.ilike(f"%{validated.city_name}%"))
    rows = q.order_by(desc(MarketIndex.period_date)).limit(12).all()
    official_sources = db.query(DataSource).filter(
        DataSource.slug.in_(["rbi_dbie", "nhb_residex", "mospi"])
    ).all()
    return {
        "index_records": [
            {
                "index_name": sanitize_untrusted_document(r.index_name, 120),
                "series": sanitize_untrusted_document(r.index_series, 120),
                "period_date": r.period_date.isoformat(),
                "index_value": r.index_value,
                "yoy_change_pct": r.yoy_change_pct,
                "is_synthetic": r.is_synthetic,
                "data_origin": r.data_origin,
            }
            for r in rows
        ],
        "official_source_statuses": [
            {
                "name": s.name,
                "status": s.connection_status,
                "last_checked_at": s.last_checked_at.isoformat() if s.last_checked_at else None,
                "note": sanitize_untrusted_document(s.last_error or "", 250),
            }
            for s in official_sources
        ],
    }


def tool_retrieve_locality_information(
    db: Session,
    locality_name: Optional[str] = None,
    city_name: Optional[str] = None,
) -> Dict[str, Any]:
    validated = LocalityInfoInput(
        locality_name=_sanitize_arg_value(locality_name),
        city_name=_sanitize_arg_value(city_name),
    )
    loc = None
    if validated.locality_name:
        loc_q = db.query(Locality).filter(Locality.name.ilike(f"%{validated.locality_name}%"))
        if validated.city_name:
            loc_q = loc_q.join(City, Locality.city_id == City.id).filter(City.name.ilike(f"%{validated.city_name}%"))
        loc = loc_q.first()

    if loc:
        city = db.query(City).filter(City.id == loc.city_id).first()
        infra = (
            db.query(InfrastructureProject)
            .filter((InfrastructureProject.locality_id == loc.id) | (InfrastructureProject.city_id == loc.city_id))
            .all()
        )
        anomalies = db.query(Anomaly).filter(Anomaly.locality_id == loc.id).order_by(desc(Anomaly.detected_at)).limit(5).all()
        return {
            "found": True,
            "scope": "locality",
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
                "last_data_update_at": loc.last_data_update_at.isoformat() if loc.last_data_update_at else None,
            },
            "infrastructure_projects": [
                {
                    "name": sanitize_untrusted_document(p.name, 160),
                    "category": p.category,
                    "status": p.status,
                    "expected_completion_year": p.expected_completion_year,
                    "verification_status": p.verification_status,
                    "source_url": p.source_url,
                    "updated_at": p.retrieved_at.isoformat() if p.retrieved_at else None,
                }
                for p in infra
            ],
            "recent_anomalies": [
                {
                    "anomaly_type": a.anomaly_type,
                    "category": a.anomaly_category,
                    "severity": a.severity,
                    "explanation": sanitize_untrusted_document(a.explanation, 280),
                }
                for a in anomalies
            ],
        }

    if validated.city_name:
        city = db.query(City).filter(City.name.ilike(f"%{validated.city_name}%")).first()
        if city:
            infra = db.query(InfrastructureProject).filter(InfrastructureProject.city_id == city.id).all()
            city_locs = db.query(Locality).filter(Locality.city_id == city.id).all()
            return {
                "found": True,
                "scope": "city",
                "city": {
                    "id": city.id,
                    "name": city.name,
                    "region": city.region,
                    "data_availability_status": city.data_availability_status,
                    "data_coverage_score": city.data_coverage_score,
                    "forecast_available": bool(city.forecast_available),
                    "tracked_localities": [l.name for l in city_locs],
                    "last_data_update_at": city.last_data_update_at.isoformat() if city.last_data_update_at else None,
                },
                "infrastructure_projects": [
                    {
                        "name": sanitize_untrusted_document(p.name, 160),
                        "category": p.category,
                        "status": p.status,
                        "expected_completion_year": p.expected_completion_year,
                        "verification_status": p.verification_status,
                        "source_url": p.source_url,
                        "updated_at": p.retrieved_at.isoformat() if p.retrieved_at else None,
                    }
                    for p in infra
                ],
                "recent_anomalies": [],
            }

    target_label = validated.locality_name or validated.city_name or "(unspecified)"
    return {"found": False, "message": f"Geography '{target_label}' not found in geographical database."}


def tool_estimate_property_valuation(
    db: Session,
    locality_name: Optional[str] = None,
    city_name: Optional[str] = None,
    built_up_area_sqft: float = 1500.0,
    bedrooms: int = 3,
    bathrooms: int = 2,
    property_type: str = "apartment",
    property_segment: str = "residential",
    property_age_years: float = 3.0,
) -> Dict[str, Any]:
    validated = PropertyValuationToolInput(
        locality_name=_sanitize_arg_value(locality_name),
        city_name=_sanitize_arg_value(city_name),
        property_segment=property_segment,
        property_type=property_type,
        built_up_area_sqft=built_up_area_sqft,
        bedrooms=bedrooms,
        bathrooms=bathrooms,
        property_age_years=property_age_years,
    )
    loc = None
    city = None
    if validated.locality_name:
        loc_q = db.query(Locality).filter(Locality.name.ilike(f"%{validated.locality_name}%"))
        if validated.city_name:
            loc_q = loc_q.join(City, Locality.city_id == City.id).filter(City.name.ilike(f"%{validated.city_name}%"))
        loc = loc_q.first()
        if not loc and not validated.city_name:
            # Maybe user typed a city name in locality_name slot
            city = db.query(City).filter(City.name.ilike(f"%{validated.locality_name}%")).first()

    if not loc and not city and validated.city_name:
        city = db.query(City).filter(City.name.ilike(f"%{validated.city_name}%")).first()

    if not loc and not city:
        missing = validated.locality_name or validated.city_name or "unspecified location"
        return {
            "available": False,
            "unavailable_reason": f"Geography '{missing}' is not mapped in PROPHECY AI. Supported modeled markets are the 5 NCR pilot cities (Delhi, Noida, Greater Noida, Ghaziabad, Gurugram).",
            "data_quality_warnings": ["Requested location is not present in the geographical database."],
        }

    payload: Dict[str, Any] = {
        "property_segment": validated.property_segment,
        "property_type": validated.property_type,
        "built_up_area_sqft": validated.built_up_area_sqft,
        "bedrooms": validated.bedrooms,
        "bathrooms": validated.bathrooms,
        "property_age_years": validated.property_age_years,
        "floor_number": 4,
        "total_floors": 14,
        "parking_available": True,
        "condition": "good",
    }
    if loc:
        payload["locality_id"] = loc.id
    elif city:
        payload["city_id"] = city.id

    return estimate_property_valuation(db, payload)


def tool_retrieve_validated_forecasts(
    db: Session,
    locality_name: Optional[str] = None,
    city_name: Optional[str] = None,
    property_category: str = "apartment",
    property_segment: str = "residential",
    observation_type: str = "asking_price",
    horizon_months: int = 12,
) -> Dict[str, Any]:
    validated = ForecastToolInput(
        locality_name=_sanitize_arg_value(locality_name),
        city_name=_sanitize_arg_value(city_name),
        property_category=property_category,
        property_segment=property_segment,
        observation_type=observation_type,
        horizon_months=horizon_months,
    )
    loc_id = None
    city_id = None
    if validated.locality_name:
        loc = db.query(Locality).filter(Locality.name.ilike(f"%{validated.locality_name}%")).first()
        if loc:
            loc_id = loc.id
            city_id = loc.city_id
    if not loc_id and validated.city_name:
        c = db.query(City).filter(City.name.ilike(f"%{validated.city_name}%")).first()
        if c:
            city_id = c.id

    if not loc_id and not city_id:
        missing = validated.locality_name or validated.city_name
        if missing:
            return {
                "forecast_status": "unavailable",
                "data_sufficiency_status": "insufficient_data",
                "reliability_tier": "unavailable",
                "forecast": [],
                "reason": f"Geography '{missing}' is not mapped in the platform database; no forecast can be generated.",
                "limitations": ["No historical price series exists for the requested location."],
            }
        # Only expose multi-city forecast readiness overview if user didn't name a city/locality
        cov = get_city_forecast_coverage(db)
        return {
            "forecast_status": "unavailable",
            "data_sufficiency_status": "geography_required",
            "reliability_tier": "unavailable",
            "forecast": [],
            "reason": (
                f"Specify one of the {cov['forecast_ready_cities']} forecast-ready cities "
                "(Delhi, Noida, Greater Noida, Ghaziabad, Gurugram) or a tracked locality to run a forecast."
            ),
            "coverage_summary": {
                "total_cities": cov["total_cities"],
                "forecast_ready_cities": cov["forecast_ready_cities"],
            },
            "limitations": ["A specific city or locality is required for horizon forecasting."],
        }

    return generate_market_forecast(
        db,
        city_id=city_id,
        locality_id=loc_id,
        property_category=validated.property_category,
        property_segment=validated.property_segment,
        observation_type=validated.observation_type,
        horizon_months=validated.horizon_months,
    )


def tool_search_verified_news(
    db: Session,
    query_text: Optional[str] = None,
    city_name: Optional[str] = None,
    locality_name: Optional[str] = None,
    limit: int = 6,
) -> Dict[str, Any]:
    validated = InfraNewsSearchInput(
        query_text=_sanitize_arg_value(query_text),
        city_name=_sanitize_arg_value(city_name),
        locality_name=_sanitize_arg_value(locality_name),
        limit=limit,
    )
    term = validated.locality_name or validated.city_name or validated.query_text
    q = db.query(NewsArticle).order_by(desc(NewsArticle.retrieved_at))
    if term:
        q = q.filter(
            NewsArticle.headline.ilike(f"%{term}%")
            | NewsArticle.location.ilike(f"%{term}%")
            | NewsArticle.category.ilike(f"%{term}%")
        )
    articles = q.limit(validated.limit).all()

    infra_q = db.query(InfrastructureProject)
    if validated.city_name:
        infra_q = infra_q.join(City, InfrastructureProject.city_id == City.id).filter(
            City.name.ilike(f"%{validated.city_name}%")
        )
    elif validated.query_text:
        infra_q = infra_q.filter(
            InfrastructureProject.name.ilike(f"%{validated.query_text}%")
            | InfrastructureProject.category.ilike(f"%{validated.query_text}%")
        )
    infra_rows = infra_q.limit(validated.limit).all()

    return {
        "count": len(articles),
        "articles": [
            {
                "headline": sanitize_untrusted_document(a.headline, 300),
                "original_source": sanitize_untrusted_document(a.original_source, 120),
                "location": sanitize_untrusted_document(a.location, 100),
                "category": a.category,
                "published_at": a.published_at.isoformat() if a.published_at else None,
                "retrieved_at": a.retrieved_at.isoformat(),
                "source_url": a.source_url,
                "verification_status": a.verification_status,
            }
            for a in articles
        ],
        "infrastructure_projects": [
            {
                "name": sanitize_untrusted_document(p.name, 160),
                "category": p.category,
                "status": p.status,
                "expected_completion_year": p.expected_completion_year,
                "verification_status": p.verification_status,
                "source_url": p.source_url,
                "updated_at": p.retrieved_at.isoformat() if p.retrieved_at else None,
            }
            for p in infra_rows
        ],
    }


def _resolve_comparison_entity(db: Session, name: str) -> Optional[Dict[str, Any]]:
    loc = db.query(Locality).filter(Locality.name.ilike(f"%{name}%")).first()
    if loc:
        city = db.query(City).filter(City.id == loc.city_id).first()
        ask = (
            db.query(MarketObservation)
            .filter(
                MarketObservation.locality_id == loc.id,
                MarketObservation.property_category == "apartment",
                MarketObservation.property_segment == "residential",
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
                MarketObservation.property_segment == "residential",
                MarketObservation.observation_type == "registered_transaction",
            )
            .order_by(desc(MarketObservation.period_date))
            .first()
        )
        infra_cnt = (
            db.query(func.count(InfrastructureProject.id))
            .filter((InfrastructureProject.locality_id == loc.id) | (InfrastructureProject.city_id == loc.city_id))
            .scalar()
            or 0
        )
        return {
            "scope": "locality",
            "name": loc.name,
            "locality": loc.name,
            "city": city.name if city else None,
            "data_availability_status": loc.data_availability_status,
            "data_coverage_score": loc.data_coverage_score,
            "latest_asking_psf_inr": ask.median_price_sqft_inr if ask else loc.median_price_sqft_inr,
            "asking_yoy_pct": ask.yoy_change_pct if ask else None,
            "latest_registered_psf_inr": reg.median_price_sqft_inr if reg else None,
            "latest_period": ask.period_date.isoformat() if ask else (reg.period_date.isoformat() if reg else None),
            "infra_project_count": infra_cnt,
            "data_origin": ask.data_origin if ask else loc.data_availability_status,
            "rental_yield_status": "unavailable (no verified rental dataset integrated)",
        }

    city = db.query(City).filter(City.name.ilike(f"%{name}%")).first()
    if city:
        ask_rows = (
            db.query(MarketObservation)
            .filter(
                MarketObservation.city_id == city.id,
                MarketObservation.property_category == "apartment",
                MarketObservation.property_segment == "residential",
                MarketObservation.observation_type == "asking_price",
            )
            .order_by(desc(MarketObservation.period_date))
            .all()
        )
        reg_rows = (
            db.query(MarketObservation)
            .filter(
                MarketObservation.city_id == city.id,
                MarketObservation.property_category == "apartment",
                MarketObservation.property_segment == "residential",
                MarketObservation.observation_type == "registered_transaction",
            )
            .order_by(desc(MarketObservation.period_date))
            .all()
        )
        latest_period = ask_rows[0].period_date if ask_rows else (reg_rows[0].period_date if reg_rows else None)
        ask_at_latest = [r for r in ask_rows if latest_period and r.period_date == latest_period]
        reg_at_latest = [r for r in reg_rows if latest_period and r.period_date == latest_period]
        ask_med = (
            round(sum(r.median_price_sqft_inr for r in ask_at_latest) / len(ask_at_latest), 1)
            if ask_at_latest
            else None
        )
        yoy_vals = [r.yoy_change_pct for r in ask_at_latest if r.yoy_change_pct is not None]
        ask_yoy = round(sum(yoy_vals) / len(yoy_vals), 2) if yoy_vals else None
        reg_med = (
            round(sum(r.median_price_sqft_inr for r in reg_at_latest) / len(reg_at_latest), 1)
            if reg_at_latest
            else None
        )
        infra_cnt = (
            db.query(func.count(InfrastructureProject.id))
            .filter(InfrastructureProject.city_id == city.id)
            .scalar()
            or 0
        )
        return {
            "scope": "city",
            "name": city.name,
            "locality": f"{city.name} (City Aggregate)",
            "city": city.name,
            "data_availability_status": city.data_availability_status,
            "data_coverage_score": city.data_coverage_score,
            "latest_asking_psf_inr": ask_med,
            "asking_yoy_pct": ask_yoy,
            "latest_registered_psf_inr": reg_med,
            "latest_period": latest_period.isoformat() if latest_period else None,
            "infra_project_count": infra_cnt,
            "data_origin": ask_at_latest[0].data_origin if ask_at_latest else city.data_availability_status,
            "rental_yield_status": "unavailable (no verified rental dataset integrated)",
        }

    return None


def tool_compare_geographies(db: Session, entity_a: str, entity_b: str) -> Dict[str, Any]:
    validated = CompareGeographiesInput(
        entity_a=_sanitize_arg_value(entity_a) or "",
        entity_b=_sanitize_arg_value(entity_b) or "",
    )
    res_a = _resolve_comparison_entity(db, validated.entity_a)
    res_b = _resolve_comparison_entity(db, validated.entity_b)
    warnings: List[str] = []
    if not res_a:
        warnings.append(f"Geography '{validated.entity_a}' was not found in the database.")
    if not res_b:
        warnings.append(f"Geography '{validated.entity_b}' was not found in the database.")
    if res_a and res_b and res_a["data_availability_status"] != res_b["data_availability_status"]:
        warnings.append(
            f"Coverage mismatch: {res_a['name']} is '{res_a['data_availability_status']}' "
            f"while {res_b['name']} is '{res_b['data_availability_status']}'."
        )
    if (res_a and res_a["latest_registered_psf_inr"] is None) or (
        res_b and res_b["latest_registered_psf_inr"] is None
    ):
        warnings.append("Registered transaction series is unavailable for at least one compared geography.")
    return {
        "locality_a": res_a,
        "locality_b": res_b,
        "comparability_warnings": warnings,
        "overall_ranking_applied": False,
    }


def tool_compare_localities(db: Session, locality_a: str, locality_b: str) -> Dict[str, Any]:
    """Backwards-compatible alias supporting both localities and cities."""
    return tool_compare_geographies(db, entity_a=locality_a, entity_b=locality_b)


def tool_check_data_freshness(db: Session) -> Dict[str, Any]:
    sources = db.query(DataSource).all()
    latest_obs = db.query(MarketObservation).order_by(desc(MarketObservation.collection_timestamp)).first()
    latest_news = db.query(NewsArticle).order_by(desc(NewsArticle.retrieved_at)).first()
    return {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "latest_observation_collected_at": latest_obs.collection_timestamp.isoformat() if latest_obs else None,
        "latest_observation_period": latest_obs.period_date.isoformat() if latest_obs else None,
        "latest_observation_origin": latest_obs.data_origin if latest_obs else None,
        "latest_news_retrieved_at": latest_news.retrieved_at.isoformat() if latest_news else None,
        "sources": [
            {
                "slug": s.slug,
                "name": s.name,
                "status": s.connection_status,
                "last_checked_at": s.last_checked_at.isoformat() if s.last_checked_at else None,
                "last_success_at": s.last_success_at.isoformat() if s.last_success_at else None,
                "last_error": redact_sensitive_strings(sanitize_untrusted_document(s.last_error or "", 220)),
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
                "geography_scope": ev.geography_scope if ev else None,
                "mae": ev.mae if ev else None,
                "rmse": ev.rmse if ev else None,
                "mape": ev.mape if ev else None,
                "wape": ev.wape if ev else None,
                "r2_score": ev.r2_score if ev else None,
                "directional_accuracy": ev.directional_accuracy if ev else None,
                "data_drift_psi": ev.data_drift_psi if ev else None,
                "validation_passed": ev.validation_passed if ev else False,
                "drift_status": ev.model_drift_status if ev else "unknown",
                "evaluated_at": ev.evaluated_at.isoformat() if ev and ev.evaluated_at else None,
            }
        )
    return {"models": output}


def tool_generate_market_report(db: Session, city_name: str = "Noida") -> Dict[str, Any]:
    validated = MarketReportToolInput(city_name=_sanitize_arg_value(city_name) or "Noida")
    city = db.query(City).filter(City.name.ilike(f"%{validated.city_name}%")).first()
    if not city:
        return {
            "found": False,
            "report_geography": validated.city_name,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "message": f"City '{validated.city_name}' is not present in the Indian national geography registry.",
        }

    obs = tool_retrieve_market_observations(db, city_name=city.name, limit=8)
    fc = tool_retrieve_validated_forecasts(db, city_name=city.name, horizon_months=12)
    freshness = tool_check_data_freshness(db)
    models = tool_retrieve_model_evaluation_metrics(db)
    infra = tool_retrieve_locality_information(db, city_name=city.name)
    return {
        "found": True,
        "report_geography": city.name,
        "data_availability_status": city.data_availability_status,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "recent_observations": obs,
        "forecast_12m": {
            "forecast_status": fc.get("forecast_status"),
            "data_sufficiency_status": fc.get("data_sufficiency_status"),
            "is_simulated_forecast": fc.get("is_simulated_forecast"),
            "reason": fc.get("reason"),
            "validation": fc.get("validation"),
            "terminal_forecast": fc["forecast"][-1] if fc.get("forecast") else None,
        },
        "infrastructure_count": len(infra.get("infrastructure_projects", [])),
        "data_freshness": freshness,
        "active_models": [m for m in models["models"] if m["status"] in {"production", "validated"}],
    }


def tool_analyze_market_surveillance(
    db: Session,
    city_name: Optional[str] = None,
    locality_name: Optional[str] = None,
    radius_km: float = 12.0,
) -> Dict[str, Any]:
    validated = SurveillanceIntelligenceInput(
        city_name=_sanitize_arg_value(city_name),
        locality_name=_sanitize_arg_value(locality_name),
        radius_km=radius_km,
    )
    city_id = None
    loc_id = None
    if validated.locality_name:
        loc = db.query(Locality).filter(Locality.name.ilike(f"%{validated.locality_name}%")).first()
        if loc:
            loc_id = loc.id
            city_id = loc.city_id
    if not loc_id and validated.city_name:
        c = db.query(City).filter(City.name.ilike(f"%{validated.city_name}%")).first()
        if c:
            city_id = c.id

    intel = build_surveillance_intelligence(db, city_id=city_id, locality_id=loc_id, radius_km=validated.radius_km)
    anom_q = db.query(Anomaly)
    if loc_id is not None:
        anom_q = anom_q.filter(Anomaly.locality_id == loc_id)
    elif city_id is not None:
        anom_q = anom_q.filter(Anomaly.city_id == city_id)
    anomalies = anom_q.order_by(desc(Anomaly.detected_at), desc(Anomaly.anomaly_score)).limit(8).all()
    intel["flagged_anomalies"] = [
        {
            "anomaly_type": a.anomaly_type,
            "category": a.anomaly_category,
            "severity": a.severity,
            "detector_name": a.detector_name,
            "anomaly_score": a.anomaly_score,
            "status": a.status,
            "explanation": sanitize_untrusted_document(a.explanation, 280),
            "detected_at": a.detected_at.isoformat(),
            "is_synthetic": bool((a.evidence_json or {}).get("is_synthetic", True)),
        }
        for a in anomalies
    ]
    return intel


def tool_analyze_investment_yield(
    db: Session,
    city_name: Optional[str] = None,
    locality_name: Optional[str] = None,
    purchase_price_inr: Optional[float] = None,
    expected_monthly_rent_inr: Optional[float] = None,
    vacancy_rate_pct: Optional[float] = None,
    property_type: str = "apartment",
    property_segment: str = "residential",
) -> Dict[str, Any]:
    validated = InvestmentYieldToolInput(
        city_name=_sanitize_arg_value(city_name),
        locality_name=_sanitize_arg_value(locality_name),
        purchase_price_inr=purchase_price_inr,
        expected_monthly_rent_inr=expected_monthly_rent_inr,
        vacancy_rate_pct=vacancy_rate_pct,
        property_type=property_type,
        property_segment=property_segment,
    )
    loc = None
    city = None
    if validated.locality_name:
        loc = db.query(Locality).filter(Locality.name.ilike(f"%{validated.locality_name}%")).first()
        if loc:
            city = db.query(City).filter(City.id == loc.city_id).first()
    if city is None and validated.city_name:
        city = db.query(City).filter(City.name.ilike(f"%{validated.city_name}%")).first()
    if city is None:
        return {
            "found": False,
            "message": "Specify a valid Indian city or locality (e.g., Noida Sector 150 or Gurugram) to retrieve investment context.",
        }

    if validated.purchase_price_inr is not None and validated.purchase_price_inr > 0:
        res = analyze_property_investment(
            db,
            {
                "city_id": city.id,
                "locality_id": loc.id if loc else None,
                "property_segment": validated.property_segment,
                "property_type": validated.property_type,
                "purchase_price_source": "user_input",
                "purchase_price_inr": validated.purchase_price_inr,
                "expected_monthly_rent_inr": validated.expected_monthly_rent_inr,
                "vacancy_rate_pct": validated.vacancy_rate_pct,
            },
        )
        return {"found": True, "mode": "full_analysis", **res}

    ctx = get_locality_investment_context(
        db=db,
        city_id=city.id,
        locality_id=loc.id if loc else None,
        property_category=validated.property_type if validated.property_type in {"apartment", "builder_floor"} else "apartment",
        property_segment=validated.property_segment,
    )
    return {"found": True, "mode": "locality_context_only", "locality_context": ctx}


def tool_retrieve_data_trust_provenance(
    db: Session,
    city_name: Optional[str] = None,
) -> Dict[str, Any]:
    validated = DataTrustToolInput(city_name=_sanitize_arg_value(city_name))
    report = compute_data_trust_and_provenance_report(db)
    city_cov = report.get("city_coverage") or []
    if validated.city_name:
        city_cov = [c for c in city_cov if validated.city_name.lower() in (c.get("city_name") or "").lower()]
    scorecard = report.get("quality_scorecard") or {}
    inv = report.get("inventory") or {}
    return {
        "overall_trust_score": scorecard.get("overall_data_trust_score"),
        "freshness_summary": report.get("freshness_summary"),
        "origin_breakdown": {
            "real_listings": inv.get("real_listings", 0),
            "synthetic_listings": inv.get("synthetic_listings", 0),
            "verified_official_sources": inv.get("verified_official_sources", 0),
            "total_registered_sources": inv.get("total_registered_sources", 0),
        },
        "quarantined_total": inv.get("quarantined_records_logged", 0),
        "sources": [
            {
                "name": s.get("name"),
                "slug": s.get("slug"),
                "connection_status": s.get("connection_status"),
                "verification_status": s.get("verification_status"),
                "last_success_at": s.get("last_success_at"),
                "freshness_status": s.get("freshness_status"),
            }
            for s in (report.get("sources") or [])
        ],
        "city_coverage_sample": city_cov[:8],
    }


def tool_run_market_scenario_simulation(
    db: Session,
    city_name: Optional[str] = None,
    locality_name: Optional[str] = None,
    interest_rate_delta_bps: float = 0.0,
    property_demand_change_pct: float = 0.0,
    housing_supply_change_pct: float = 0.0,
    rental_demand_change_pct: float = 0.0,
    infra_delay_months: int = 0,
    operating_cost_change_pct: float = 0.0,
    horizon_months: int = 12,
) -> Dict[str, Any]:
    validated = ScenarioToolInput(
        city_name=_sanitize_arg_value(city_name),
        locality_name=_sanitize_arg_value(locality_name),
        interest_rate_delta_bps=interest_rate_delta_bps,
        property_demand_change_pct=property_demand_change_pct,
        housing_supply_change_pct=housing_supply_change_pct,
        rental_demand_change_pct=rental_demand_change_pct,
        infra_delay_months=infra_delay_months,
        operating_cost_change_pct=operating_cost_change_pct,
        horizon_months=horizon_months if horizon_months in {3, 6, 12, 24, 36} else 12,
    )
    loc = None
    city = None
    if validated.locality_name:
        loc = db.query(Locality).filter(Locality.name.ilike(f"%{validated.locality_name}%")).first()
        if loc:
            city = db.query(City).filter(City.id == loc.city_id).first()
    if city is None and validated.city_name:
        city = db.query(City).filter(City.name.ilike(f"%{validated.city_name}%")).first()
    if city is None:
        city = db.query(City).filter(City.name == "Noida").first() or db.query(City).first()
    if city is None:
        return {"simulation_status": "unavailable", "reason": "No city records available."}

    return run_market_scenario_simulation(
        db=db,
        assumptions={
            "city_id": city.id,
            "locality_id": loc.id if loc else None,
            "property_segment": "residential",
            "property_type": "apartment",
            "horizon_months": validated.horizon_months,
            "interest_rate_delta_bps": validated.interest_rate_delta_bps,
            "property_demand_change_pct": validated.property_demand_change_pct,
            "housing_supply_change_pct": validated.housing_supply_change_pct,
            "rental_demand_change_pct": validated.rental_demand_change_pct,
            "infra_delay_months": validated.infra_delay_months,
            "operating_cost_change_pct": validated.operating_cost_change_pct,
        },
        scenario_name="Assistant Hypothetical Scenario",
        include_comparison=True,
    )


class EmptyInput(BaseModel):
    pass


# Controlled allowlist of executable backend tools
TOOL_REGISTRY: Dict[str, Tuple[Type[BaseModel], Callable[..., Dict[str, Any]], str]] = {
    "search_cities_and_localities": (
        CityLocalitySearchInput,
        tool_search_cities_and_localities,
        "Search Indian states & Union Territories, tracked urban centres, localities, or PIN codes and inspect data availability.",
    ),
    "retrieve_market_observations": (
        MarketObservationsInput,
        tool_retrieve_market_observations,
        "Retrieve monthly asking prices and registered transaction series for a city or locality.",
    ),
    "retrieve_official_housing_indices": (
        OfficialIndicesInput,
        tool_retrieve_official_housing_indices,
        "Retrieve official housing index series and RBI/NHB/MOSPI connector status.",
    ),
    "retrieve_locality_information": (
        LocalityInfoInput,
        tool_retrieve_locality_information,
        "Retrieve locality or city metadata, infrastructure projects, and detected market anomalies.",
    ),
    "estimate_property_valuation": (
        PropertyValuationToolInput,
        tool_estimate_property_valuation,
        "Run the city-aware ML valuation model for an individual property (returns unavailable if city/type is unmodeled).",
    ),
    "retrieve_validated_forecasts": (
        ForecastToolInput,
        tool_retrieve_validated_forecasts,
        "Retrieve rolling-origin validated time-series forecasts (3/6/12/24/36m) or unavailability reason.",
    ),
    "search_verified_news": (
        InfraNewsSearchInput,
        tool_search_verified_news,
        "Search tracked real-estate news headlines and infrastructure project developments.",
    ),
    "compare_geographies": (
        CompareGeographiesInput,
        tool_compare_geographies,
        "Compare two cities or localities side by side on asking price, registered prices, YoY change, and coverage.",
    ),
    "compare_localities": (
        CompareLocalitiesInput,
        tool_compare_localities,
        "Compare two specific localities side by side on asking price, registered prices, YoY change, and coverage.",
    ),
    "check_data_freshness": (
        EmptyInput,
        lambda db: tool_check_data_freshness(db),
        "Inspect latest data collection timestamps and external data connector statuses.",
    ),
    "retrieve_model_evaluation_metrics": (
        EmptyInput,
        lambda db: tool_retrieve_model_evaluation_metrics(db),
        "Retrieve registered ML model versions, MAE/RMSE/WAPE/R2 metrics, and drift status.",
    ),
    "generate_market_report": (
        MarketReportToolInput,
        tool_generate_market_report,
        "Compile a structured city-level market snapshot report combining observations, forecasts, and freshness.",
    ),
    "analyze_market_surveillance": (
        SurveillanceIntelligenceInput,
        tool_analyze_market_surveillance,
        "Analyze market anomalies, trend momentum classifications, neighbouring price divergences, macro indicators, and non-causal infrastructure proximity.",
    ),
    "analyze_investment_yield": (
        InvestmentYieldToolInput,
        tool_analyze_investment_yield,
        "Retrieve locality rental availability, historical appreciation, and compute gross/net rental yields when user purchase price and monthly rent assumptions are given.",
    ),
    "retrieve_data_trust_provenance": (
        DataTrustToolInput,
        tool_retrieve_data_trust_provenance,
        "Retrieve Phase 1 Data Trust & Provenance Centre report: source verification status, data-quality scores, quarantine counts, and city coverage.",
    ),
    "run_market_scenario_simulation": (
        ScenarioToolInput,
        tool_run_market_scenario_simulation,
        "Run a hypothetical stress scenario (interest rate, demand/supply, infrastructure delay, operating costs) and compare Baseline vs Conservative vs Optimistic outcomes.",
    ),
    # Phase A3: Strictly Read-Only Operational Intelligence Tools (requires analyst or admin)
    "get_automation_health": (
        EmptyInput,
        lambda db: tool_get_automation_health(db),
        "Inspect APScheduler state, registered job statuses, and event outbox observability metrics (read-only).",
    ),
    "get_automation_job_history": (
        OpsJobHistoryInput,
        tool_get_automation_job_history,
        "Retrieve paginated AutomationJob execution history filtered by job_key, status, or lookback hours (read-only).",
    ),
    "get_automation_execution_details": (
        OpsExecutionDetailInput,
        tool_get_automation_execution_details,
        "Inspect detailed execution diagnostics, secret-redacted errors, summary JSON, and emitted events for execution_id (read-only).",
    ),
    "get_event_processing_status": (
        OpsEventStatusInput,
        tool_get_event_processing_status,
        "Inspect transactional AutomationEvent queue counts, retries, failures, and recent event rows (read-only).",
    ),
    "get_event_details": (
        OpsEventDetailInput,
        tool_get_event_details,
        "Inspect a specific event payload, processing summary, retries, and generated notifications (read-only).",
    ),
    "get_workflow_execution_details": (
        OpsWorkflowRunInput,
        tool_get_workflow_execution_details,
        "Inspect multi-step orchestrated pipeline runs including child steps, statuses, and skipped dependencies (read-only).",
    ),
    "get_data_source_health": (
        EmptyInput,
        lambda db: tool_get_data_source_health(db),
        "Inspect registered Indian real-estate DataSource statuses, freshness, and verified vs. adapter_only state (read-only).",
    ),
    "get_quarantine_summary": (
        EmptyInput,
        lambda db: tool_get_quarantine_summary(db),
        "Inspect Data Quality scorecard, failing checks, synthetic vs real listing counts, and quarantined samples (read-only).",
    ),
    "get_model_drift_report": (
        OpsDriftInput,
        tool_get_model_drift_report,
        "Retrieve Phase 6 model input, prediction, and performance drift report with minimum-sample gating (read-only).",
    ),
    "get_city_model_coverage": (
        OfficialIndicesInput,
        tool_get_city_model_coverage,
        "Inspect ModelRegistry operational status and city-wise valuation/forecast availability without fabricating readiness (read-only).",
    ),
    "get_notification_delivery_status": (
        EmptyInput,
        lambda db: tool_get_notification_delivery_status(db),
        "Inspect in-app notification counts, critical unacknowledged items, and honest email-disabled channel status (read-only).",
    ),
    "get_operational_period_comparison": (
        OpsPeriodComparisonInput,
        tool_get_operational_period_comparison,
        "Compare automation, event, anomaly, and notification health metrics between current and previous time windows (read-only).",
    ),
}

OPERATIONAL_TOOL_NAMES = {
    "get_automation_health",
    "get_automation_job_history",
    "get_automation_execution_details",
    "get_event_processing_status",
    "get_event_details",
    "get_workflow_execution_details",
    "get_data_source_health",
    "get_quarantine_summary",
    "get_model_drift_report",
    "get_city_model_coverage",
    "get_notification_delivery_status",
    "get_operational_period_comparison",
}

FOCUSED_OPS_ALLOWLIST = OPERATIONAL_TOOL_NAMES | {
    "retrieve_data_trust_provenance",
    "retrieve_model_evaluation_metrics",
    "analyze_market_surveillance",
}


def execute_controlled_tool(
    db: Session,
    tool_name: str,
    raw_arguments: Optional[Dict[str, Any]] = None,
    caller_role: Optional[str] = None,
) -> Tuple[str, Dict[str, Any]]:
    """
    Validates tool_name against TOOL_REGISTRY and arguments via Pydantic.
    Enforces RBAC for privileged operational tools (`analyst` / `admin`).
    Returns (status, result_dict). Never raises uncaught exceptions to leak internals.
    """
    spec = TOOL_REGISTRY.get(tool_name)
    if not spec:
        return "rejected", {"error": f"Tool '{sanitize_untrusted_document(tool_name, 64)}' is not in the allowlisted tool registry."}

    if tool_name in OPERATIONAL_TOOL_NAMES and caller_role not in {"analyst", "admin"}:
        return "forbidden", {"error": "Operational intelligence tools require an authenticated Analyst or Admin role."}

    schema_cls, fn, _ = spec
    try:
        validated = schema_cls.model_validate(raw_arguments or {})
        kwargs = {k: v for k, v in validated.model_dump().items()}
        result = fn(db, **kwargs)
        return "success", result
    except ValidationError as ve:
        return "validation_error", {
            "error": "Tool input failed schema validation.",
            "details": [f"{'.'.join(str(x) for x in err['loc'])}: {err['msg']}" for err in ve.errors()],
        }
    except Exception:
        return "error", {"error": f"Tool '{tool_name}' encountered a backend execution failure."}


def get_openai_tool_declarations(operational_only: bool = False) -> List[Dict[str, Any]]:
    declarations: List[Dict[str, Any]] = []
    for name, (schema_cls, _, desc_text) in TOOL_REGISTRY.items():
        if operational_only and name not in FOCUSED_OPS_ALLOWLIST:
            continue
        declarations.append(
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": desc_text,
                    "parameters": schema_cls.model_json_schema(),
                },
            }
        )
    return declarations


def get_gemini_tool_declarations(operational_only: bool = False) -> List[Dict[str, Any]]:
    funcs: List[Dict[str, Any]] = []
    for name, (schema_cls, _, desc_text) in TOOL_REGISTRY.items():
        if operational_only and name not in FOCUSED_OPS_ALLOWLIST:
            continue
        schema = schema_cls.model_json_schema()
        schema.pop("title", None)
        funcs.append(
            {
                "name": name,
                "description": desc_text,
                "parameters": schema,
            }
        )
    return [{"functionDeclarations": funcs}]
