from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import Response
from sqlalchemy import desc
from sqlalchemy.orm import Session

from ai_agent.reports import render_research_report_pdf
from backend.app.api.deps import get_current_user, get_optional_user, record_audit_log
from backend.app.core.config import get_settings
from backend.app.core.rate_limit import limiter
from backend.app.core.security import sanitize_text
from backend.app.db.models import (
    Anomaly,
    City,
    GeneratedReportRecord,
    Locality,
    MarketObservation,
    MarketScenario,
    ModelRegistry,
    SavedSearch,
    State,
    User,
    UserPreference,
    WatchlistLocality,
)
from backend.app.db.session import get_db
from backend.app.schemas.api import (
    SavedSearchCreateRequest,
    SavedSearchUpdateRequest,
    UserPreferenceUpdateRequest,
    WatchlistAddRequest,
)
from data_engine.pipeline.trust_report import compute_data_trust_and_provenance_report

router = APIRouter(prefix="/workspace", tags=["Personalization & User Workspace"])
settings = get_settings()

DEFAULT_WIDGETS = {
    "watchlist": True,
    "alerts": True,
    "reports": True,
    "scenarios": True,
    "model_health": True,
}


def _serialize_preferences(pref: Optional[UserPreference]) -> Dict[str, Any]:
    if pref is None:
        return {
            "default_city_id": None,
            "default_locality_id": None,
            "preferred_property_category": "apartment",
            "preferred_property_segment": "residential",
            "preferred_theme": "navy",
            "compact_density": False,
            "notify_price_alerts": True,
            "notify_drift_alerts": True,
            "dashboard_widgets": dict(DEFAULT_WIDGETS),
            "updated_at": None,
        }
    return {
        "default_city_id": pref.default_city_id,
        "default_locality_id": pref.default_locality_id,
        "preferred_property_category": pref.preferred_property_category,
        "preferred_property_segment": pref.preferred_property_segment,
        "preferred_theme": pref.preferred_theme,
        "compact_density": pref.compact_density,
        "notify_price_alerts": pref.notify_price_alerts,
        "notify_drift_alerts": pref.notify_drift_alerts,
        "dashboard_widgets": pref.dashboard_widgets_json or dict(DEFAULT_WIDGETS),
        "updated_at": pref.updated_at.isoformat() if pref.updated_at else None,
    }


def _validate_city_locality(db: Session, city_id: Optional[int], locality_id: Optional[int]) -> tuple[Optional[City], Optional[Locality]]:
    city_obj = None
    loc_obj = None
    if city_id is not None:
        city_obj = db.query(City).filter(City.id == city_id).first()
        if not city_obj:
            raise HTTPException(status_code=422, detail=f"Invalid default city_id={city_id}.")
    if locality_id is not None:
        loc_obj = db.query(Locality).filter(Locality.id == locality_id).first()
        if not loc_obj:
            raise HTTPException(status_code=422, detail=f"Invalid locality_id={locality_id}.")
        if city_obj is not None and loc_obj.city_id != city_obj.id:
            raise HTTPException(status_code=422, detail="Selected locality does not belong to the selected city.")
    return city_obj, loc_obj


@router.get("/preferences")
def get_user_preferences(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    pref = db.query(UserPreference).filter(UserPreference.user_id == current_user.id).first()
    return _serialize_preferences(pref)


@router.put("/preferences")
def update_user_preferences(
    payload: UserPreferenceUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _, loc_obj = _validate_city_locality(db, payload.default_city_id, payload.default_locality_id)
    effective_city_id = payload.default_city_id if payload.default_city_id is not None else (loc_obj.city_id if loc_obj else None)

    pref = db.query(UserPreference).filter(UserPreference.user_id == current_user.id).first()
    if pref is None:
        pref = UserPreference(user_id=current_user.id)
        db.add(pref)

    pref.default_city_id = effective_city_id
    pref.default_locality_id = payload.default_locality_id
    pref.preferred_property_category = payload.preferred_property_category
    pref.preferred_property_segment = payload.preferred_property_segment
    pref.preferred_theme = payload.preferred_theme
    pref.compact_density = payload.compact_density
    pref.notify_price_alerts = payload.notify_price_alerts
    pref.notify_drift_alerts = payload.notify_drift_alerts
    merged_widgets = dict(DEFAULT_WIDGETS)
    for k, v in (payload.dashboard_widgets or {}).items():
        if k in merged_widgets:
            merged_widgets[k] = bool(v)
    pref.dashboard_widgets_json = merged_widgets

    db.commit()
    db.refresh(pref)
    record_audit_log(db, request, action="update_preferences", resource="/workspace/preferences", user=current_user)
    return _serialize_preferences(pref)


@router.get("/watchlist")
def list_watchlist(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        db.query(WatchlistLocality, Locality, City)
        .join(Locality, WatchlistLocality.locality_id == Locality.id)
        .join(City, Locality.city_id == City.id)
        .filter(WatchlistLocality.user_id == current_user.id)
        .order_by(desc(WatchlistLocality.created_at), desc(WatchlistLocality.id))
        .all()
    )
    items = []
    for wl, loc, city in rows:
        latest_obs = (
            db.query(MarketObservation)
            .filter(
                MarketObservation.locality_id == loc.id,
                MarketObservation.observation_type == "asking_price",
                MarketObservation.validation_status == "validated",
            )
            .order_by(desc(MarketObservation.period_date))
            .first()
        )
        items.append(
            {
                "id": wl.id,
                "city_id": city.id,
                "city_name": city.name,
                "locality_id": loc.id,
                "locality_name": loc.name,
                "notes": wl.notes,
                "data_availability_status": loc.data_availability_status,
                "median_price_sqft_inr": latest_obs.median_price_sqft_inr if latest_obs else loc.median_price_sqft_inr,
                "yoy_change_pct": latest_obs.yoy_change_pct if latest_obs else None,
                "latest_period": latest_obs.period_date.isoformat() if latest_obs else None,
                "is_synthetic": bool(latest_obs.is_synthetic) if latest_obs else ("demonstration" in loc.data_availability_status),
                "data_origin": latest_obs.data_origin if latest_obs else loc.data_availability_status,
                "created_at": wl.created_at.isoformat(),
            }
        )
    return {"items": items}


@router.post("/watchlist", status_code=status.HTTP_201_CREATED)
def add_to_watchlist(
    payload: WatchlistAddRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    loc = db.query(Locality).filter(Locality.id == payload.locality_id).first()
    if not loc:
        raise HTTPException(status_code=422, detail="Invalid locality_id.")
    existing = (
        db.query(WatchlistLocality)
        .filter(
            WatchlistLocality.user_id == current_user.id,
            WatchlistLocality.locality_id == loc.id,
        )
        .first()
    )
    clean_notes = sanitize_text(payload.notes, 240)
    if existing:
        if clean_notes:
            existing.notes = clean_notes
            db.commit()
        return {"id": existing.id, "locality_id": loc.id, "already_saved": True}

    item = WatchlistLocality(
        user_id=current_user.id,
        city_id=loc.city_id,
        locality_id=loc.id,
        notes=clean_notes,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    record_audit_log(db, request, action="add_watchlist", resource=f"/workspace/watchlist/{item.id}", user=current_user, status_code=201)
    return {"id": item.id, "locality_id": loc.id, "city_id": loc.city_id, "already_saved": False}


@router.delete("/watchlist/{item_id}")
def remove_from_watchlist(
    item_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    item = db.query(WatchlistLocality).filter(WatchlistLocality.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Watchlist item not found.")
    if item.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied: watchlist item belongs to another user.")
    db.delete(item)
    db.commit()
    record_audit_log(db, request, action="remove_watchlist", resource=f"/workspace/watchlist/{item_id}", user=current_user)
    return {"deleted": True, "id": item_id}


@router.get("/searches")
def list_saved_searches(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        db.query(SavedSearch)
        .filter(SavedSearch.user_id == current_user.id)
        .order_by(desc(SavedSearch.updated_at), desc(SavedSearch.id))
        .limit(50)
        .all()
    )
    all_states = {s.id: s.name for s in db.query(State).all()}
    all_cities = {c.id: c for c in db.query(City).all()}
    loc_map = {l.id: l.name for l in db.query(Locality).all()}
    return {
        "items": [
            {
                "id": s.id,
                "name": s.name,
                "target_module": s.target_module,
                "state_id": all_cities[s.city_id].state_id if s.city_id in all_cities else None,
                "state_name": (
                    all_states.get(all_cities[s.city_id].state_id) if s.city_id in all_cities else None
                ),
                "city_id": s.city_id,
                "city_name": all_cities[s.city_id].name if s.city_id in all_cities else None,
                "locality_id": s.locality_id,
                "locality_name": loc_map.get(s.locality_id) if s.locality_id else None,
                "property_category": s.property_category,
                "property_segment": s.property_segment,
                "filters": s.filters_json or {},
                "updated_at": s.updated_at.isoformat() if s.updated_at else s.created_at.isoformat(),
            }
            for s in rows
        ]
    }


@router.post("/searches", status_code=status.HTTP_201_CREATED)
def create_saved_search(
    payload: SavedSearchCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _, loc_obj = _validate_city_locality(db, payload.city_id, payload.locality_id)
    eff_city_id = payload.city_id if payload.city_id is not None else (loc_obj.city_id if loc_obj else None)
    row = SavedSearch(
        user_id=current_user.id,
        name=sanitize_text(payload.name, 120),
        target_module=payload.target_module,
        city_id=eff_city_id,
        locality_id=payload.locality_id,
        property_category=payload.property_category,
        property_segment=payload.property_segment,
        filters_json=payload.filters or {},
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    record_audit_log(db, request, action="create_saved_search", resource=f"/workspace/searches/{row.id}", user=current_user, status_code=201)
    return {
        "id": row.id,
        "name": row.name,
        "target_module": row.target_module,
        "city_id": row.city_id,
        "locality_id": row.locality_id,
        "property_category": row.property_category,
        "property_segment": row.property_segment,
        "filters": row.filters_json,
    }


@router.patch("/searches/{search_id}")
def update_saved_search(
    search_id: int,
    payload: SavedSearchUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    row = db.query(SavedSearch).filter(SavedSearch.id == search_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Saved search not found.")
    if row.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied: saved search belongs to another user.")

    if payload.city_id is not None or payload.locality_id is not None:
        _validate_city_locality(
            db,
            payload.city_id if payload.city_id is not None else row.city_id,
            payload.locality_id if payload.locality_id is not None else row.locality_id,
        )
    if payload.name is not None:
        row.name = sanitize_text(payload.name, 120)
    if payload.target_module is not None:
        row.target_module = payload.target_module
    if payload.city_id is not None:
        row.city_id = payload.city_id
    if payload.locality_id is not None:
        row.locality_id = payload.locality_id
    if payload.property_category is not None:
        row.property_category = payload.property_category
    if payload.property_segment is not None:
        row.property_segment = payload.property_segment
    if payload.filters is not None:
        row.filters_json = payload.filters

    db.commit()
    db.refresh(row)
    record_audit_log(db, request, action="update_saved_search", resource=f"/workspace/searches/{search_id}", user=current_user)
    return {
        "id": row.id,
        "name": row.name,
        "target_module": row.target_module,
        "city_id": row.city_id,
        "locality_id": row.locality_id,
        "property_category": row.property_category,
        "property_segment": row.property_segment,
        "filters": row.filters_json,
    }


@router.delete("/searches/{search_id}")
def delete_saved_search(
    search_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    row = db.query(SavedSearch).filter(SavedSearch.id == search_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Saved search not found.")
    if row.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied: saved search belongs to another user.")
    db.delete(row)
    db.commit()
    record_audit_log(db, request, action="delete_saved_search", resource=f"/workspace/searches/{search_id}", user=current_user)
    return {"deleted": True, "id": search_id}


@router.get("/reports")
def list_generated_reports(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        db.query(GeneratedReportRecord)
        .filter(GeneratedReportRecord.user_id == current_user.id)
        .order_by(desc(GeneratedReportRecord.created_at), desc(GeneratedReportRecord.id))
        .limit(40)
        .all()
    )
    return {
        "items": [
            {
                "id": r.id,
                "report_id": r.report_id,
                "report_type": r.report_type,
                "title": r.title,
                "city_id": r.city_id,
                "locality_id": r.locality_id,
                "scope": (r.payload_json or {}).get("scope"),
                "executive_summary": (r.payload_json or {}).get("executive_summary", ""),
                "is_hypothetical": r.report_type == "market_scenario",
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.get("/reports/{record_id}")
def get_generated_report_detail(
    record_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    row = db.query(GeneratedReportRecord).filter(GeneratedReportRecord.id == record_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Saved report not found.")
    if row.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied: report belongs to another user.")
    return {
        "id": row.id,
        "report_id": row.report_id,
        "report_type": row.report_type,
        "title": row.title,
        "created_at": row.created_at.isoformat(),
        "report": row.payload_json,
    }


@router.post("/reports/{record_id}/export-pdf")
@limiter.limit(settings.RATE_LIMIT_AGENT)
def export_saved_report_pdf(
    record_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    row = db.query(GeneratedReportRecord).filter(GeneratedReportRecord.id == record_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Saved report not found.")
    if row.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied: report belongs to another user.")
    pdf_bytes = render_research_report_pdf(row.payload_json)
    record_audit_log(
        db,
        request,
        action="reexport_saved_report_pdf",
        resource=f"/workspace/reports/{record_id}/export-pdf",
        user=current_user,
    )
    filename = f"prophecy_{row.report_type}_{row.report_id}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete("/reports/{record_id}")
def delete_generated_report(
    record_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    row = db.query(GeneratedReportRecord).filter(GeneratedReportRecord.id == record_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Saved report not found.")
    if row.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied: report belongs to another user.")
    db.delete(row)
    db.commit()
    record_audit_log(db, request, action="delete_saved_report", resource=f"/workspace/reports/{record_id}", user=current_user)
    return {"deleted": True, "id": record_id}


@router.get("/overview-context")
def get_overview_context(
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    """
    Provides real backend system health + user-scoped workspace summary for OverviewModule.
    When unauthenticated, user-private lists remain empty and private DB rows are never exposed.
    """
    trust = compute_data_trust_and_provenance_report(db)
    total_cities = db.query(City).count()
    forecast_ready_cities = db.query(City).filter(City.forecast_available.is_(True)).count()
    prod_models = db.query(ModelRegistry).filter(ModelRegistry.status == "production").count()
    total_models = db.query(ModelRegistry).count()
    open_drift_alerts_q = db.query(Anomaly).filter(
        Anomaly.entity_type == "model_drift",
        Anomaly.status == "open",
    )
    open_drift_alerts_count = open_drift_alerts_q.count()
    open_drift_alerts = open_drift_alerts_q.order_by(desc(Anomaly.detected_at)).limit(5).all()
    inv = trust.get("inventory") or {}
    qcard = trust.get("quality_scorecard") or {}

    resp: Dict[str, Any] = {
        "authenticated": current_user is not None,
        "platform_health": {
            "total_cities": total_cities,
            "forecast_ready_cities": forecast_ready_cities,
            "verified_sources": inv.get("verified_official_sources", 0),
            "configured_sources": inv.get("total_registered_sources", 0),
            "overall_quality_score": qcard.get("overall_data_trust_score"),
            "production_models": prod_models,
            "total_models": total_models,
            "open_drift_alerts_count": open_drift_alerts_count,
            "open_drift_alerts": [
                {
                    "id": d.id,
                    "drift_category": d.anomaly_type,
                    "severity": d.severity,
                    "message": d.explanation,
                    "detected_at": d.detected_at.isoformat(),
                }
                for d in open_drift_alerts
            ],
        },
        "preferences": _serialize_preferences(None),
        "watchlist": [],
        "saved_searches": [],
        "recent_reports": [],
        "saved_scenarios": [],
    }

    if current_user is not None:
        pref = db.query(UserPreference).filter(UserPreference.user_id == current_user.id).first()
        resp["preferences"] = _serialize_preferences(pref)
        resp["watchlist"] = list_watchlist(db=db, current_user=current_user)["items"][:8]
        resp["saved_searches"] = list_saved_searches(db=db, current_user=current_user)["items"][:8]
        resp["recent_reports"] = list_generated_reports(db=db, current_user=current_user)["items"][:8]
        scenarios = (
            db.query(MarketScenario)
            .filter(MarketScenario.user_id == current_user.id)
            .order_by(desc(MarketScenario.updated_at))
            .limit(8)
            .all()
        )
        city_map = {c.id: c.name for c in db.query(City).all()}
        resp["saved_scenarios"] = [
            {
                "id": sc.id,
                "name": sc.name,
                "city_id": sc.city_id,
                "city_name": city_map.get(sc.city_id),
                "locality_id": sc.locality_id,
                "price_adjustment_pct": ((sc.latest_result_json or {}).get("scenario_outputs") or {}).get("price_adjustment_pct"),
                "projected_psf_inr": ((sc.latest_result_json or {}).get("scenario_outputs") or {}).get("projected_psf_inr"),
                "is_hypothetical": True,
                "updated_at": sc.updated_at.isoformat() if sc.updated_at else sc.created_at.isoformat(),
            }
            for sc in scenarios
        ]

    return resp
