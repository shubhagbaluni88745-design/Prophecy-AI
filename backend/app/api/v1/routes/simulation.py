from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.api.deps import get_current_user, record_audit_log
from backend.app.core.config import get_settings
from backend.app.core.rate_limit import limiter
from backend.app.core.security import sanitize_text
from backend.app.db.models import MarketScenario, User
from backend.app.db.session import get_db
from backend.app.schemas.api import ScenarioRunRequest, ScenarioSaveRequest, ScenarioUpdateRequest
from ml_engine.simulation.scenario_engine import run_market_scenario_simulation

router = APIRouter(prefix="/simulation", tags=["Scenario-Based Market Simulation"])
settings = get_settings()


@router.post("/run")
@limiter.limit(settings.RATE_LIMIT_DEFAULT)
def execute_scenario_simulation(
    request: Request,
    payload: ScenarioRunRequest,
    db: Session = Depends(get_db),
):
    try:
        return run_market_scenario_simulation(
            db=db,
            assumptions=payload.assumptions.model_dump(),
            scenario_name=sanitize_text(payload.scenario_name, 100),
            include_comparison=payload.include_comparison,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get("/scenarios")
def list_user_scenarios(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        db.query(MarketScenario)
        .filter(MarketScenario.user_id == current_user.id)
        .order_by(desc(MarketScenario.updated_at), desc(MarketScenario.id))
        .limit(50)
        .all()
    )
    return {
        "items": [
            {
                "id": s.id,
                "name": s.name,
                "notes": s.notes,
                "city_id": s.city_id,
                "locality_id": s.locality_id,
                "assumptions": s.assumptions_json,
                "latest_result_summary": {
                    "simulation_status": (s.latest_result_json or {}).get("simulation_status"),
                    "projected_psf_inr": ((s.latest_result_json or {}).get("scenario_outputs") or {}).get("projected_psf_inr"),
                    "price_adjustment_pct": ((s.latest_result_json or {}).get("scenario_outputs") or {}).get("price_adjustment_pct"),
                },
                "created_at": s.created_at.isoformat(),
                "updated_at": s.updated_at.isoformat() if s.updated_at else s.created_at.isoformat(),
            }
            for s in rows
        ]
    }


@router.post("/scenarios", status_code=status.HTTP_201_CREATED)
def save_user_scenario(
    payload: ScenarioSaveRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    clean_name = sanitize_text(payload.name, 120)
    clean_notes = sanitize_text(payload.notes, 500)
    assump_dict = payload.assumptions.model_dump()
    try:
        result = run_market_scenario_simulation(
            db=db,
            assumptions=assump_dict,
            scenario_name=clean_name,
            include_comparison=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    row = MarketScenario(
        user_id=current_user.id,
        city_id=assump_dict["city_id"],
        locality_id=assump_dict.get("locality_id"),
        name=clean_name,
        notes=clean_notes,
        assumptions_json=assump_dict,
        latest_result_json=result,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    record_audit_log(
        db,
        request,
        action="save_scenario",
        resource=f"/simulation/scenarios/{row.id}",
        user=current_user,
        status_code=201,
    )
    return {
        "id": row.id,
        "name": row.name,
        "notes": row.notes,
        "assumptions": row.assumptions_json,
        "result": row.latest_result_json,
        "created_at": row.created_at.isoformat(),
    }


def _get_owned_scenario(db: Session, scenario_id: int, user_id: int) -> MarketScenario:
    row = db.query(MarketScenario).filter(MarketScenario.id == scenario_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Scenario not found.")
    if row.user_id != user_id:
        raise HTTPException(status_code=403, detail="Access denied: scenario belongs to another user.")
    return row


@router.get("/scenarios/{scenario_id}")
def get_user_scenario(
    scenario_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    row = _get_owned_scenario(db, scenario_id, current_user.id)
    return {
        "id": row.id,
        "name": row.name,
        "notes": row.notes,
        "assumptions": row.assumptions_json,
        "result": row.latest_result_json,
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat() if row.updated_at else row.created_at.isoformat(),
    }


@router.patch("/scenarios/{scenario_id}")
def update_user_scenario(
    scenario_id: int,
    payload: ScenarioUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    row = _get_owned_scenario(db, scenario_id, current_user.id)
    if payload.name is not None:
        row.name = sanitize_text(payload.name, 120)
    if payload.notes is not None:
        row.notes = sanitize_text(payload.notes, 500)
    if payload.assumptions is not None:
        assump = payload.assumptions.model_dump()
        try:
            row.latest_result_json = run_market_scenario_simulation(
                db=db,
                assumptions=assump,
                scenario_name=row.name,
                include_comparison=True,
            )
            row.city_id = assump["city_id"]
            row.locality_id = assump.get("locality_id")
            row.assumptions_json = assump
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
    db.commit()
    db.refresh(row)
    record_audit_log(
        db,
        request,
        action="update_scenario",
        resource=f"/simulation/scenarios/{row.id}",
        user=current_user,
    )
    return {
        "id": row.id,
        "name": row.name,
        "notes": row.notes,
        "assumptions": row.assumptions_json,
        "result": row.latest_result_json,
    }


@router.delete("/scenarios/{scenario_id}")
def delete_user_scenario(
    scenario_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    row = _get_owned_scenario(db, scenario_id, current_user.id)
    db.delete(row)
    db.commit()
    record_audit_log(
        db,
        request,
        action="delete_scenario",
        resource=f"/simulation/scenarios/{scenario_id}",
        user=current_user,
    )
    return {"deleted": True, "id": scenario_id}
