from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.db.session import get_db
from backend.app.schemas.api import PropertyValuationRequest
from ml_engine.valuation.predictor import estimate_property_valuation, get_city_valuation_coverage

router = APIRouter(prefix="/property", tags=["Property Valuation"])


@router.get("/coverage")
def get_valuation_coverage(db: Session = Depends(get_db)):
    try:
        return get_city_valuation_coverage(db)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@router.post("/valuation")
def valuate_property(payload: PropertyValuationRequest, db: Session = Depends(get_db)):
    try:
        return estimate_property_valuation(db, payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
