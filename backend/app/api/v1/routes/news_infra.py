from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.db.models import City, InfrastructureProject, Locality, NewsArticle
from backend.app.db.session import get_db

router = APIRouter(tags=["News & Infrastructure"])


@router.get("/news")
def list_news(
    category: Optional[str] = Query(default=None),
    location: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
):
    q = db.query(NewsArticle)
    if category:
        q = q.filter(NewsArticle.category == category)
    if location:
        q = q.filter(NewsArticle.location.ilike(f"%{location}%"))
    total = q.count()
    items = q.order_by(desc(NewsArticle.retrieved_at)).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "total": total,
        "page": page,
        "items": [
            {
                "id": n.id,
                "headline": n.headline,
                "summary": n.summary,
                "original_source": n.original_source,
                "published_at": n.published_at.isoformat() if n.published_at else None,
                "retrieved_at": n.retrieved_at.isoformat(),
                "location": n.location,
                "category": n.category,
                "source_url": n.source_url,
                "verification_status": n.verification_status,
                "is_synthetic": n.is_synthetic,
                "data_origin": n.data_origin,
            }
            for n in items
        ],
    }


@router.get("/infrastructure")
def list_infrastructure(
    city_id: Optional[int] = Query(default=None),
    category: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    q = (
        db.query(InfrastructureProject, City, Locality)
        .join(City, InfrastructureProject.city_id == City.id)
        .outerjoin(Locality, InfrastructureProject.locality_id == Locality.id)
    )
    if city_id:
        q = q.filter(InfrastructureProject.city_id == city_id)
    if category:
        q = q.filter(InfrastructureProject.category == category)
    if status:
        q = q.filter(InfrastructureProject.status == status)
    rows = q.order_by(InfrastructureProject.expected_completion_year.asc()).all()
    return {
        "total": len(rows),
        "items": [
            {
                "id": p.id,
                "name": p.name,
                "city": c.name,
                "locality": l.name if l else None,
                "category": p.category,
                "status": p.status,
                "corridor_or_line": p.corridor_or_line,
                "expected_completion_year": p.expected_completion_year,
                "estimated_budget_cr": p.estimated_budget_cr,
                "impact_radius_km": p.impact_radius_km,
                "latitude": p.latitude,
                "longitude": p.longitude,
                "source_url": p.source_url,
                "verification_status": p.verification_status,
                "data_origin": p.data_origin,
                "retrieved_at": p.retrieved_at.isoformat(),
            }
            for p, c, l in rows
        ],
    }
