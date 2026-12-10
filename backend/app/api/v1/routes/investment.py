from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.app.db.session import get_db
from backend.app.schemas.api import InvestmentAnalysisRequest
from backend.app.services.investment import (
    analyze_property_investment,
    get_locality_investment_context,
)

router = APIRouter(prefix="/investment", tags=["Investment & Rental Yield Intelligence"])


@router.get("/locality-intelligence")
def get_investment_locality_intelligence(
    city_id: int = Query(..., ge=1),
    locality_id: Optional[int] = Query(default=None, ge=1),
    property_category: str = Query(default="apartment", pattern="^(apartment|builder_floor|independent_house|villa|plot)$"),
    property_segment: str = Query(default="residential", pattern="^(residential|commercial)$"),
    db: Session = Depends(get_db),
):
    try:
        cat = property_category if property_category in {"apartment", "builder_floor"} else "apartment"
        return get_locality_investment_context(
            db=db,
            city_id=city_id,
            locality_id=locality_id,
            property_category=cat,
            property_segment=property_segment,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/analyze")
def run_investment_analysis(
    payload: InvestmentAnalysisRequest,
    db: Session = Depends(get_db),
):
    try:
        return analyze_property_investment(db, payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
