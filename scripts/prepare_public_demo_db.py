"""
Safe Public Demo Database Bootstrap Script (Phase H2).

Prepares a clean, separate public demo database (e.g., Supabase PostgreSQL) from
code-controlled reference data and labeled synthetic baseline WITHOUT migrating
dev `prophecy_dev.db` users, 12.6k quarantine payloads, audit logs, or local chats.

Usage (only after explicit user approval against target DATABASE_URL):
    python scripts/prepare_public_demo_db.py
"""

from __future__ import annotations

import os
from pathlib import Path
import sys
from typing import Any, Dict

from sqlalchemy import func

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.core.config import get_settings
from backend.app.db.models import (
    City,
    District,
    EconomicIndicator,
    InfrastructureProject,
    Locality,
    MarketIndex,
    MarketObservation,
    ModelRegistry,
    PropertyListing,
    State,
    Transaction,
    User,
)
from backend.app.db.session import SessionLocal
from data_engine.pipeline.d3_readiness import compute_d3_geographic_and_state_coverage
from data_engine.pipeline.demo_generator import seed_geography_and_sources, seed_synthetic_demo_data
from ml_engine.anomaly.detector import run_anomaly_detection
from ml_engine.valuation.trainer import train_valuation_models


def prepare_demo_database(train_models: bool = True) -> Dict[str, Any]:
    """
    Populates an already-migrated target database (`alembic upgrade head`) with:
      - 36 States/UTs, 85 districts, 89 cities, 23 localities
      - Official baseline datasets (LGD, Census 2011, RBI All-India HPI, MoHUA metro)
      - Clearly labeled synthetic NCR/demo baseline rows (is_synthetic=True)
      - Zero private dev users/passwords, zero quarantine dumps, zero dev audit logs
    """
    settings = get_settings()
    if settings.is_production_like:
        for weak_var in ("DEMO_ADMIN_PASSWORD", "DEMO_ANALYST_PASSWORD", "DEMO_VIEWER_PASSWORD"):
            val = (os.getenv(weak_var) or "").strip()
            if val in {"ProphecyAdmin!2026", "ProphecyAnalyst!2026", "ProphecyViewer!2026"}:
                raise RuntimeError(f"Refusing to run with hardcoded development password in {weak_var}.")

    with SessionLocal() as db:
        geo_summary = seed_geography_and_sources(db)
        demo_summary = seed_synthetic_demo_data(db)

        train_summary = None
        if train_models:
            existing_prod = (
                db.query(ModelRegistry)
                .filter(ModelRegistry.engine_type == "valuation", ModelRegistry.status == "production")
                .first()
            )
            if not existing_prod:
                train_summary = train_valuation_models(db)
            run_anomaly_detection(db)

        cov = compute_d3_geographic_and_state_coverage(db)
        counts = {
            "states": db.query(func.count(State.id)).scalar() or 0,
            "districts": db.query(func.count(District.id)).scalar() or 0,
            "cities": db.query(func.count(City.id)).scalar() or 0,
            "localities": db.query(func.count(Locality.id)).scalar() or 0,
            "infrastructure_projects": db.query(func.count(InfrastructureProject.id)).scalar() or 0,
            "market_indices": db.query(func.count(MarketIndex.id)).scalar() or 0,
            "economic_indicators": db.query(func.count(EconomicIndicator.id)).scalar() or 0,
            "market_observations_total": db.query(func.count(MarketObservation.id)).scalar() or 0,
            "verified_property_listings": db.query(func.count(PropertyListing.id)).filter(PropertyListing.is_synthetic.is_(False)).scalar() or 0,
            "verified_transactions": db.query(func.count(Transaction.id)).filter(Transaction.is_synthetic.is_(False)).scalar() or 0,
            "users_count": db.query(func.count(User.id)).scalar() or 0,
            "cities_ready_for_real_data_training": cov["summary"]["cities_ready_for_real_data_training"],
        }
        return {
            "geography_seed": geo_summary,
            "demo_seed": demo_summary,
            "training": train_summary,
            "counts": counts,
        }


if __name__ == "__main__":
    summary = prepare_demo_database(train_models=True)
    print("Public Demo DB Prepared:", summary["counts"])
