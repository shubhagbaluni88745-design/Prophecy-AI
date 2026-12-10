from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from backend.app.db.models import (
    City,
    DataSource,
    EconomicIndicator,
    InfrastructureProject,
    Locality,
    MarketObservation,
    ModelEvaluation,
    ModelRegistry,
    PropertyListing,
    State,
    Transaction,
)
from ml_engine.valuation.predictor import estimate_property_valuation


FINANCIAL_DISCLAIMER = (
    "All yields, cash flows, and sensitivity scenarios are deterministic mathematical calculations based on "
    "user-entered assumptions and historical/synthetic platform records where available. They exclude any "
    "taxes, brokerage, vacancy, stamp duty, or financing costs not supplied above, do not guarantee future "
    "investment returns or property appreciation, and do not constitute personalised investment advice."
)


def compute_emi_breakdown(
    principal_inr: float,
    annual_interest_rate_pct: float,
    loan_tenure_years: int,
) -> Dict[str, Any]:
    """Deterministic reducing-balance monthly EMI and cumulative interest breakdown."""
    if principal_inr <= 0 or loan_tenure_years <= 0:
        return {
            "principal_inr": 0.0,
            "annual_interest_rate_pct": round(float(annual_interest_rate_pct), 4),
            "loan_tenure_years": int(loan_tenure_years),
            "total_months": max(0, int(loan_tenure_years) * 12),
            "monthly_emi_inr": 0.0,
            "first_month_interest_inr": 0.0,
            "first_month_principal_inr": 0.0,
            "total_payment_inr": 0.0,
            "total_interest_inr": 0.0,
        }

    months = int(loan_tenure_years) * 12
    monthly_rate = (float(annual_interest_rate_pct) / 100.0) / 12.0
    if monthly_rate <= 0.0:
        emi = principal_inr / months
        first_interest = 0.0
    else:
        growth = (1.0 + monthly_rate) ** months
        emi = principal_inr * monthly_rate * growth / (growth - 1.0)
        first_interest = principal_inr * monthly_rate

    total_payment = emi * months
    total_interest = max(0.0, total_payment - principal_inr)
    first_principal = max(0.0, emi - first_interest)

    return {
        "principal_inr": round(principal_inr, 2),
        "annual_interest_rate_pct": round(float(annual_interest_rate_pct), 4),
        "loan_tenure_years": int(loan_tenure_years),
        "total_months": months,
        "monthly_emi_inr": round(emi, 2),
        "first_month_interest_inr": round(first_interest, 2),
        "first_month_principal_inr": round(first_principal, 2),
        "total_payment_inr": round(total_payment, 2),
        "total_interest_inr": round(total_interest, 2),
    }


def compute_investment_metrics(
    purchase_price_inr: float,
    monthly_rent_inr: Optional[float],
    registration_stamp_duty_inr: Optional[float] = None,
    brokerage_inr: Optional[float] = None,
    furnishing_inr: Optional[float] = None,
    other_acquisition_costs_inr: Optional[float] = None,
    vacancy_rate_pct: Optional[float] = None,
    monthly_maintenance_inr: Optional[float] = None,
    annual_property_tax_inr: Optional[float] = None,
    annual_insurance_and_repairs_inr: Optional[float] = None,
    other_annual_operating_costs_inr: Optional[float] = None,
    monthly_emi_inr: Optional[float] = 0.0,
) -> Dict[str, Any]:
    """Computes Gross/Net Yield, Acquisition Cost, and Cash Flow with explicit missing-cost tracking."""
    if purchase_price_inr is None or purchase_price_inr <= 0:
        raise ValueError("purchase_price_inr must be strictly positive (> 0).")

    excluded_fields: List[str] = []
    acq_map = {
        "registration_stamp_duty_inr": registration_stamp_duty_inr,
        "brokerage_inr": brokerage_inr,
        "furnishing_inr": furnishing_inr,
        "other_acquisition_costs_inr": other_acquisition_costs_inr,
    }
    additional_acq = 0.0
    for key, val in acq_map.items():
        if val is None:
            excluded_fields.append(key)
        else:
            additional_acq += float(val)

    total_acquisition_cost = float(purchase_price_inr) + additional_acq
    if total_acquisition_cost <= 0:
        raise ValueError("total_acquisition_cost must be strictly positive.")

    opex_map = {
        "monthly_maintenance_inr": monthly_maintenance_inr,
        "annual_property_tax_inr": annual_property_tax_inr,
        "annual_insurance_and_repairs_inr": annual_insurance_and_repairs_inr,
        "other_annual_operating_costs_inr": other_annual_operating_costs_inr,
    }
    for key, val in opex_map.items():
        if val is None:
            excluded_fields.append(key)

    if vacancy_rate_pct is None:
        excluded_fields.append("vacancy_rate_pct")
        eff_vacancy_pct = 0.0
    else:
        eff_vacancy_pct = float(vacancy_rate_pct)

    annual_maintenance = float(monthly_maintenance_inr or 0.0) * 12.0
    annual_tax = float(annual_property_tax_inr or 0.0)
    annual_ins_repairs = float(annual_insurance_and_repairs_inr or 0.0)
    annual_other_opex = float(other_annual_operating_costs_inr or 0.0)
    annual_opex = annual_maintenance + annual_tax + annual_ins_repairs + annual_other_opex
    monthly_opex = annual_opex / 12.0

    # Determine net-yield completeness honestly
    core_cost_inputs = [
        monthly_maintenance_inr,
        annual_property_tax_inr,
        vacancy_rate_pct,
        registration_stamp_duty_inr,
    ]
    supplied_core_count = sum(1 for x in core_cost_inputs if x is not None)
    any_cost_supplied = any(
        x is not None
        for x in [
            registration_stamp_duty_inr,
            brokerage_inr,
            furnishing_inr,
            other_acquisition_costs_inr,
            vacancy_rate_pct,
            monthly_maintenance_inr,
            annual_property_tax_inr,
            annual_insurance_and_repairs_inr,
            other_annual_operating_costs_inr,
        ]
    )
    if supplied_core_count == len(core_cost_inputs):
        net_completeness = "complete"
    elif any_cost_supplied:
        net_completeness = "partial_missing_cost_inputs"
    else:
        net_completeness = "incomplete_no_operating_or_acquisition_costs"

    acquisition_breakdown = {
        "purchase_price_inr": round(float(purchase_price_inr), 2),
        "registration_stamp_duty_inr": round(float(registration_stamp_duty_inr), 2)
        if registration_stamp_duty_inr is not None
        else None,
        "brokerage_inr": round(float(brokerage_inr), 2) if brokerage_inr is not None else None,
        "furnishing_inr": round(float(furnishing_inr), 2) if furnishing_inr is not None else None,
        "other_acquisition_costs_inr": round(float(other_acquisition_costs_inr), 2)
        if other_acquisition_costs_inr is not None
        else None,
        "additional_acquisition_costs_total_inr": round(additional_acq, 2),
        "total_acquisition_cost_inr": round(total_acquisition_cost, 2),
    }

    if monthly_rent_inr is None:
        return {
            "yield_status": "insufficient_inputs",
            "missing_required_inputs": ["expected_monthly_rent_inr"],
            "acquisition_breakdown": acquisition_breakdown,
            "annual_gross_rental_income_inr": None,
            "annual_vacancy_loss_inr": None,
            "effective_annual_rental_income_inr": None,
            "effective_monthly_rental_income_inr": None,
            "annual_operating_expenses_inr": round(annual_opex, 2),
            "monthly_operating_expenses_inr": round(monthly_opex, 2),
            "net_operating_income_annual_inr": None,
            "gross_rental_yield_pct": None,
            "net_rental_yield_pct": None,
            "net_yield_completeness": net_completeness,
            "monthly_cash_flow_inr": None,
            "annual_cash_flow_inr": None,
            "excluded_cost_fields": excluded_fields,
        }

    annual_gross_rent = float(monthly_rent_inr) * 12.0
    annual_vacancy_loss = annual_gross_rent * (eff_vacancy_pct / 100.0)
    effective_annual_rent = max(0.0, annual_gross_rent - annual_vacancy_loss)
    effective_monthly_rent = effective_annual_rent / 12.0
    noi_annual = effective_annual_rent - annual_opex

    gross_yield_pct = (annual_gross_rent / float(purchase_price_inr)) * 100.0
    net_yield_pct = (noi_annual / total_acquisition_cost) * 100.0

    emi_val = float(monthly_emi_inr or 0.0)
    monthly_cash_flow = effective_monthly_rent - monthly_opex - emi_val
    annual_cash_flow = monthly_cash_flow * 12.0

    return {
        "yield_status": "calculated",
        "missing_required_inputs": [],
        "acquisition_breakdown": acquisition_breakdown,
        "annual_gross_rental_income_inr": round(annual_gross_rent, 2),
        "annual_vacancy_loss_inr": round(annual_vacancy_loss, 2),
        "effective_annual_rental_income_inr": round(effective_annual_rent, 2),
        "effective_monthly_rental_income_inr": round(effective_monthly_rent, 2),
        "annual_operating_expenses_inr": round(annual_opex, 2),
        "monthly_operating_expenses_inr": round(monthly_opex, 2),
        "net_operating_income_annual_inr": round(noi_annual, 2),
        "gross_rental_yield_pct": round(gross_yield_pct, 2),
        "net_rental_yield_pct": round(net_yield_pct, 2),
        "net_yield_completeness": net_completeness,
        "monthly_cash_flow_inr": round(monthly_cash_flow, 2),
        "annual_cash_flow_inr": round(annual_cash_flow, 2),
        "excluded_cost_fields": excluded_fields,
    }


def get_locality_investment_context(
    db: Session,
    city_id: int,
    locality_id: Optional[int] = None,
    property_category: str = "apartment",
    property_segment: str = "residential",
) -> Dict[str, Any]:
    """
    Retrieves verified/synthetic market, appreciation, rental feed status, segment breakdown,
    Phase 1 source provenance, and Phase 2 valuation model reliability for a city/locality.
    Never fabricates rental prices or appreciation when observations are unavailable.
    """
    city_row = (
        db.query(City, State)
        .join(State, City.state_id == State.id)
        .filter(City.id == city_id)
        .first()
    )
    if not city_row:
        raise ValueError(f"City id {city_id} not found.")
    city, state = city_row

    loc: Optional[Locality] = None
    if locality_id is not None:
        loc = db.query(Locality).filter(Locality.id == locality_id).first()
        if not loc:
            raise ValueError(f"Locality id {locality_id} not found.")
        if loc.city_id != city.id:
            raise ValueError(f"Locality '{loc.name}' does not belong to city '{city.name}'.")

    # Query observations scoped to locality or city
    obs_q = db.query(MarketObservation).filter(
        MarketObservation.city_id == city.id,
        MarketObservation.property_category == property_category,
        MarketObservation.property_segment == property_segment,
        MarketObservation.validation_status == "validated",
    )
    if loc is not None:
        obs_q = obs_q.filter(MarketObservation.locality_id == loc.id)
    obs_rows = obs_q.order_by(MarketObservation.period_date.asc()).all()

    ask_by_period: Dict[str, List[MarketObservation]] = {}
    reg_by_period: Dict[str, List[MarketObservation]] = {}
    asking_rent_rows: List[MarketObservation] = []
    verified_rent_rows: List[MarketObservation] = []
    source_ids = set()
    latest_collect_ts: Optional[datetime] = None

    for o in obs_rows:
        source_ids.add(o.source_id)
        if latest_collect_ts is None or o.collection_timestamp > latest_collect_ts:
            latest_collect_ts = o.collection_timestamp
        p_iso = o.period_date.isoformat()
        if o.observation_type == "asking_price":
            ask_by_period.setdefault(p_iso, []).append(o)
        elif o.observation_type == "registered_transaction":
            reg_by_period.setdefault(p_iso, []).append(o)
        elif o.observation_type == "asking_rent":
            asking_rent_rows.append(o)
        elif o.observation_type == "verified_rental":
            verified_rent_rows.append(o)

    sorted_ask_periods = sorted(ask_by_period.keys())
    sorted_reg_periods = sorted(reg_by_period.keys())

    latest_ask_psf: Optional[float] = None
    latest_ask_yoy: Optional[float] = None
    latest_ask_period: Optional[str] = None
    ask_origin: Optional[str] = None
    ask_is_synthetic: bool = False
    if sorted_ask_periods:
        latest_p = sorted_ask_periods[-1]
        latest_ask_period = latest_p
        items = ask_by_period[latest_p]
        latest_ask_psf = round(sum(x.median_price_sqft_inr for x in items) / len(items), 2)
        yoy_vals = [x.yoy_change_pct for x in items if x.yoy_change_pct is not None]
        if yoy_vals and len(sorted_ask_periods) >= 12:
            latest_ask_yoy = round(sum(yoy_vals) / len(yoy_vals), 2)
        ask_origin = items[-1].data_origin
        ask_is_synthetic = any(x.is_synthetic for x in items)

    latest_reg_psf: Optional[float] = None
    latest_reg_period: Optional[str] = None
    if sorted_reg_periods:
        latest_rp = sorted_reg_periods[-1]
        latest_reg_period = latest_rp
        items = reg_by_period[latest_rp]
        latest_reg_psf = round(sum(x.median_price_sqft_inr for x in items) / len(items), 2)

    # Historical Capital Appreciation (only when >= 12 distinct periods exist)
    months_count = len(sorted_ask_periods)
    if months_count >= 12:
        first_p = sorted_ask_periods[0]
        last_p = sorted_ask_periods[-1]
        first_psf = sum(x.median_price_sqft_inr for x in ask_by_period[first_p]) / len(ask_by_period[first_p])
        last_psf = sum(x.median_price_sqft_inr for x in ask_by_period[last_p]) / len(ask_by_period[last_p])
        d0 = datetime.fromisoformat(first_p)
        d1 = datetime.fromisoformat(last_p)
        span_months = max(1, (d1.year - d0.year) * 12 + (d1.month - d0.month))
        cumulative_pct = ((last_psf - first_psf) / first_psf * 100.0) if first_psf > 0 else None
        cagr_pct = (
            (((last_psf / first_psf) ** (12.0 / span_months) - 1.0) * 100.0)
            if (first_psf > 0 and last_psf > 0 and span_months >= 12)
            else None
        )
        historical_appreciation = {
            "available": True,
            "observation_months": months_count,
            "start_period": first_p,
            "end_period": last_p,
            "start_asking_psf_inr": round(first_psf, 2),
            "end_asking_psf_inr": round(last_psf, 2),
            "latest_12m_yoy_pct": latest_ask_yoy,
            "cumulative_change_pct": round(cumulative_pct, 2) if cumulative_pct is not None else None,
            "annualized_cagr_pct": round(cagr_pct, 2) if cagr_pct is not None else None,
            "is_synthetic": ask_is_synthetic,
            "data_origin": ask_origin or city.data_availability_status,
            "is_historical_observation_only": True,
            "is_guarantee_of_future_return": False,
            "note": (
                "Observed historical price change across available periods only. "
                "Past movement does not guarantee future appreciation."
            ),
        }
    else:
        historical_appreciation = {
            "available": False,
            "observation_months": months_count,
            "start_period": sorted_ask_periods[0] if sorted_ask_periods else None,
            "end_period": sorted_ask_periods[-1] if sorted_ask_periods else None,
            "start_asking_psf_inr": None,
            "end_asking_psf_inr": None,
            "latest_12m_yoy_pct": None,
            "cumulative_change_pct": None,
            "annualized_cagr_pct": None,
            "is_synthetic": ask_is_synthetic,
            "data_origin": ask_origin or city.data_availability_status,
            "is_historical_observation_only": True,
            "is_guarantee_of_future_return": False,
            "note": (
                f"Historical appreciation withheld: requires >= 12 validated monthly observations "
                f"(currently {months_count} month(s) for this scope)."
            ),
        }

    # Rental Intelligence — separate asking rent from verified rental transactions strictly
    asking_rent_available = len(asking_rent_rows) > 0
    verified_rental_available = len(verified_rent_rows) > 0
    rental_intelligence = {
        "rental_data_available": asking_rent_available or verified_rental_available,
        "asking_rent": {
            "available": asking_rent_available,
            "observation_count": len(asking_rent_rows),
            "median_rent_psf_inr": round(asking_rent_rows[-1].median_price_sqft_inr, 2)
            if asking_rent_available
            else None,
            "yoy_change_pct": asking_rent_rows[-1].yoy_change_pct if asking_rent_available else None,
            "latest_period": asking_rent_rows[-1].period_date.isoformat() if asking_rent_available else None,
            "data_origin": asking_rent_rows[-1].data_origin if asking_rent_available else "unavailable",
        },
        "verified_rental_transactions": {
            "available": verified_rental_available,
            "observation_count": len(verified_rent_rows),
            "median_rent_psf_inr": round(verified_rent_rows[-1].median_price_sqft_inr, 2)
            if verified_rental_available
            else None,
            "yoy_change_pct": verified_rent_rows[-1].yoy_change_pct if verified_rental_available else None,
            "latest_period": verified_rent_rows[-1].period_date.isoformat() if verified_rental_available else None,
            "data_origin": verified_rent_rows[-1].data_origin if verified_rental_available else "unavailable",
        },
        "gross_rental_yield_observed_pct": None,
        "net_rental_yield_observed_pct": None,
        "rental_demand_indicator": (
            "available_from_observations"
            if (asking_rent_available or verified_rental_available)
            else "unavailable_no_verified_rental_feed"
        ),
        "historical_rental_movement": (
            f"{asking_rent_rows[-1].yoy_change_pct:+.2f}% YoY"
            if (asking_rent_available and asking_rent_rows[-1].yoy_change_pct is not None)
            else "Unavailable — no historical rental time-series integrated."
        ),
        "note": (
            "Rental yield and rent PSF are not fabricated. Enter expected monthly rent below to compute "
            "user-assumption yields, or await verified rental feed ingestion."
        ),
    }

    # Property segment breakdown across residential/commercial in the same city/locality scope
    seg_rows = (
        db.query(
            MarketObservation.property_segment,
            MarketObservation.property_category,
            func.count(MarketObservation.id),
            func.avg(MarketObservation.median_price_sqft_inr),
        )
        .filter(
            MarketObservation.city_id == city.id,
            MarketObservation.observation_type == "asking_price",
            MarketObservation.validation_status == "validated",
        )
    )
    if loc is not None:
        seg_rows = seg_rows.filter(MarketObservation.locality_id == loc.id)
    seg_summary = [
        {
            "property_segment": seg,
            "property_category": cat,
            "observation_count": int(cnt),
            "avg_asking_psf_inr": round(float(avg_psf), 2) if avg_psf is not None else None,
            "rental_data_available": False,
        }
        for seg, cat, cnt, avg_psf in seg_rows.group_by(
            MarketObservation.property_segment, MarketObservation.property_category
        ).all()
    ]

    # City-level locality peers for factual context (explicitly NOT ranked)
    city_localities = db.query(Locality).filter(Locality.city_id == city.id).order_by(Locality.name.asc()).all()
    peer_summaries = []
    for pl in city_localities[:8]:
        p_obs = (
            db.query(MarketObservation)
            .filter(
                MarketObservation.locality_id == pl.id,
                MarketObservation.property_category == property_category,
                MarketObservation.property_segment == property_segment,
                MarketObservation.observation_type == "asking_price",
                MarketObservation.validation_status == "validated",
            )
            .order_by(desc(MarketObservation.period_date))
            .first()
        )
        peer_summaries.append(
            {
                "locality_id": pl.id,
                "locality_name": pl.name,
                "asking_psf_inr": p_obs.median_price_sqft_inr if p_obs else pl.median_price_sqft_inr,
                "yoy_change_pct": p_obs.yoy_change_pct if p_obs else None,
                "data_availability_status": pl.data_availability_status,
                "rental_yield_available": False,
                "data_origin": p_obs.data_origin if p_obs else pl.data_availability_status,
            }
        )

    # Phase 1 Source Provenance + Macro Repo Rate Reference
    if source_ids:
        sources = db.query(DataSource).filter(DataSource.id.in_(list(source_ids))).all()
    else:
        sources = []

    repo_ind = (
        db.query(EconomicIndicator)
        .filter(EconomicIndicator.indicator_code == "DEMO_REPO_RATE")
        .order_by(desc(EconomicIndicator.period_date))
        .first()
    )

    # Phase 2 Valuation Model availability & holdout metrics
    val_models = (
        db.query(ModelRegistry)
        .filter(ModelRegistry.engine_type == "valuation", ModelRegistry.status.in_(["production", "validated"]))
        .order_by(ModelRegistry.trained_at.desc())
        .all()
    )
    active_val_model = val_models[0] if val_models else None
    val_eval = None
    if active_val_model:
        val_eval = (
            db.query(ModelEvaluation)
            .filter(ModelEvaluation.model_id == active_val_model.id, ModelEvaluation.geography_scope == city.name)
            .order_by(desc(ModelEvaluation.evaluated_at))
            .first()
        )

    infra_count = (
        db.query(func.count(InfrastructureProject.id))
        .filter(InfrastructureProject.city_id == city.id)
        .scalar()
        or 0
    )
    listing_count = (
        db.query(func.count(PropertyListing.id))
        .filter(
            PropertyListing.locality_id == loc.id if loc else PropertyListing.locality_id.in_([p.id for p in city_localities]),
            PropertyListing.validation_status == "validated",
            PropertyListing.is_duplicate.is_(False),
        )
        .scalar()
        or 0
        if (loc or city_localities)
        else 0
    )
    txn_count = (
        db.query(func.count(Transaction.id))
        .filter(
            Transaction.locality_id == loc.id if loc else Transaction.locality_id.in_([p.id for p in city_localities]),
            Transaction.validation_status == "validated",
        )
        .scalar()
        or 0
        if (loc or city_localities)
        else 0
    )

    return {
        "geography": {
            "city_id": city.id,
            "city_name": city.name,
            "state_name": state.name,
            "region": city.region,
            "locality_id": loc.id if loc else None,
            "locality_name": loc.name if loc else None,
            "data_availability_status": loc.data_availability_status if loc else city.data_availability_status,
            "data_coverage_score": loc.data_coverage_score if loc else city.data_coverage_score,
        },
        "market_snapshot": {
            "property_category": property_category,
            "property_segment": property_segment,
            "latest_asking_psf_inr": latest_ask_psf,
            "latest_asking_period": latest_ask_period,
            "latest_registered_psf_inr": latest_reg_psf,
            "latest_registered_period": latest_reg_period,
            "validated_listings_count": int(listing_count),
            "validated_transactions_count": int(txn_count),
            "infrastructure_projects_count": int(infra_count),
            "is_synthetic": ask_is_synthetic,
            "data_origin": ask_origin or city.data_availability_status,
            "latest_collection_timestamp": latest_collect_ts.isoformat() if latest_collect_ts else None,
            "infra_causation_disclaimer": (
                "Proximity to planned or under-construction infrastructure projects does not guarantee property appreciation."
            ),
        },
        "historical_appreciation": historical_appreciation,
        "rental_intelligence": rental_intelligence,
        "segment_comparison": seg_summary,
        "locality_peers": peer_summaries,
        "overall_ranking_applied": False,
        "macro_reference": {
            "indicator_name": repo_ind.indicator_name if repo_ind else None,
            "value": repo_ind.value if repo_ind else None,
            "unit": repo_ind.unit if repo_ind else None,
            "period_date": repo_ind.period_date.isoformat() if repo_ind else None,
            "is_synthetic": repo_ind.is_synthetic if repo_ind else False,
            "data_origin": repo_ind.data_origin if repo_ind else "unavailable",
            "note": "Reference policy rate only — never automatically applied as user home-loan interest rate.",
        },
        "valuation_model_status": {
            "model_available_for_city": val_eval is not None and bool(val_eval.validation_passed),
            "model_name": active_val_model.model_name if active_val_model else None,
            "version": active_val_model.version if active_val_model else None,
            "operational_status": (
                "demonstration-only"
                if (active_val_model and active_val_model.training_data_origin in {"synthetic_demo", "synthetic_baseline"})
                else ("trained" if active_val_model else "unavailable")
            ),
            "city_holdout_mae_psf": val_eval.mae if val_eval else None,
            "city_holdout_mape_pct": val_eval.mape if val_eval else None,
        },
        "provenance": {
            "sources": [
                {
                    "name": s.name,
                    "slug": s.slug,
                    "connection_status": s.connection_status,
                    "verification_status": s.verification_status,
                    "source_attribution": s.source_attribution,
                    "last_success_at": s.last_success_at.isoformat() if s.last_success_at else None,
                }
                for s in sources
            ],
            "latest_observation_period": latest_ask_period,
            "latest_collection_timestamp": latest_collect_ts.isoformat() if latest_collect_ts else None,
        },
    }


def analyze_property_investment(db: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Executes complete Phase 4 investment, rental yield, financing, and hypothetical sensitivity
    analysis grounded in verified locality observations & Phase 1/2 provenance.
    """
    city_id = int(payload["city_id"])
    locality_id = payload.get("locality_id")
    prop_segment = payload.get("property_segment", "residential")
    prop_type = payload.get("property_type", "apartment")

    context = get_locality_investment_context(
        db=db,
        city_id=city_id,
        locality_id=locality_id,
        property_category=prop_type if prop_type in {"apartment", "builder_floor"} else "apartment",
        property_segment=prop_segment,
    )

    # 1. Resolve purchase price (user_input vs platform model_estimate)
    purchase_source = payload.get("purchase_price_source", "user_input")
    valuation_meta: Optional[Dict[str, Any]] = None
    price_origin_label = "user_assumption"

    if purchase_source == "valuation_estimate":
        val_req = {
            "city_id": city_id,
            "locality_id": locality_id,
            "property_segment": prop_segment,
            "property_type": prop_type,
            "built_up_area_sqft": float(payload["built_up_area_sqft"]),
            "bedrooms": payload.get("bedrooms", 3),
            "bathrooms": payload.get("bathrooms", 2),
            "property_age_years": payload.get("property_age_years", 2.0),
            "floor_number": payload.get("floor_number", 3),
            "total_floors": payload.get("total_floors", 12),
            "parking_available": payload.get("parking_available", True),
            "condition": payload.get("condition", "good"),
        }
        val_out = estimate_property_valuation(db, val_req)
        if val_out.get("valuation_status") != "available" or not val_out.get("estimated_value_inr"):
            return {
                "analysis_status": "unavailable",
                "unavailable_reason": val_out.get("unavailable_reason")
                or "Platform property valuation estimate is unavailable for this city/segment; switch to manual purchase price input.",
                "locality_context": context,
                "valuation_estimate": val_out,
                "disclaimer": FINANCIAL_DISCLAIMER,
            }
        purchase_price = float(val_out["estimated_value_inr"])
        price_origin_label = "model_estimate"
        valuation_meta = {
            "estimated_value_inr": val_out["estimated_value_inr"],
            "estimated_price_per_sqft_inr": val_out["estimated_price_per_sqft_inr"],
            "prediction_interval_inr": val_out.get("prediction_interval_inr"),
            "model_info": val_out.get("model_info"),
            "is_simulated_estimate": val_out.get("is_simulated_estimate", True),
        }
    else:
        purchase_price = float(payload["purchase_price_inr"])

    # 2. Resolve Financing & EMI breakdown strictly from user-entered financing parameters
    use_financing = bool(payload.get("use_financing", False))
    financing_summary: Dict[str, Any] = {
        "financing_enabled": use_financing,
        "financing_status": "not_applied" if not use_financing else "incomplete_inputs",
        "origin_label": "user_assumption",
        "missing_financing_fields": [],
        "down_payment_inr": None,
        "ltv_pct": None,
        "emi_breakdown": None,
    }
    monthly_emi_for_cashflow = 0.0

    if use_financing:
        raw_loan = payload.get("loan_amount_inr")
        raw_dp = payload.get("down_payment_inr")
        rate = payload.get("annual_interest_rate_pct")
        tenure = payload.get("loan_tenure_years")

        missing_fin: List[str] = []
        if raw_loan is None and raw_dp is None:
            missing_fin.append("loan_amount_inr_or_down_payment_inr")
        if rate is None:
            missing_fin.append("annual_interest_rate_pct")
        if tenure is None:
            missing_fin.append("loan_tenure_years")

        if missing_fin:
            financing_summary["missing_financing_fields"] = missing_fin
            financing_summary["financing_status"] = "incomplete_inputs"
        else:
            if raw_loan is not None:
                loan_amt = float(raw_loan)
                dp_amt = float(raw_dp) if raw_dp is not None else max(0.0, purchase_price - loan_amt)
            else:
                dp_amt = float(raw_dp or 0.0)
                loan_amt = max(0.0, purchase_price - dp_amt)

            emi_data = compute_emi_breakdown(loan_amt, float(rate), int(tenure))
            monthly_emi_for_cashflow = float(emi_data["monthly_emi_inr"])
            ltv_pct = round((loan_amt / purchase_price) * 100.0, 2) if purchase_price > 0 else 0.0
            financing_summary = {
                "financing_enabled": True,
                "financing_status": "computed",
                "origin_label": "user_assumption",
                "missing_financing_fields": [],
                "down_payment_inr": round(dp_amt, 2),
                "down_payment_pct": round((dp_amt / purchase_price) * 100.0, 2) if purchase_price > 0 else None,
                "ltv_pct": ltv_pct,
                "emi_breakdown": emi_data,
            }

    # 3. Resolve Rental Input: NEVER fabricate monthly rent if absent & DB has no rental feed
    monthly_rent = payload.get("expected_monthly_rent_inr")
    rent_origin_label = "user_assumption" if monthly_rent is not None else "unavailable"

    if use_financing and financing_summary["financing_status"] != "computed":
        eff_emi: Optional[float] = None
    else:
        eff_emi = monthly_emi_for_cashflow

    metrics = compute_investment_metrics(
        purchase_price_inr=purchase_price,
        monthly_rent_inr=float(monthly_rent) if monthly_rent is not None else None,
        registration_stamp_duty_inr=payload.get("registration_stamp_duty_inr"),
        brokerage_inr=payload.get("brokerage_inr"),
        furnishing_inr=payload.get("furnishing_inr"),
        other_acquisition_costs_inr=payload.get("other_acquisition_costs_inr"),
        vacancy_rate_pct=payload.get("vacancy_rate_pct"),
        monthly_maintenance_inr=payload.get("monthly_maintenance_inr"),
        annual_property_tax_inr=payload.get("annual_property_tax_inr"),
        annual_insurance_and_repairs_inr=payload.get("annual_insurance_and_repairs_inr"),
        other_annual_operating_costs_inr=payload.get("other_annual_operating_costs_inr"),
        monthly_emi_inr=eff_emi if eff_emi is not None else 0.0,
    )

    if use_financing and financing_summary["financing_status"] != "computed":
        # Do not report financing-inclusive monthly/annual cash flow with a fabricated zero EMI
        metrics["monthly_cash_flow_inr"] = None
        metrics["annual_cash_flow_inr"] = None

    # 4. Deterministic Hypothetical Sensitivity Tables & Scenario Comparison
    sensitivities: Dict[str, Any] = {
        "available": False,
        "is_hypothetical_scenario": True,
        "note": "Hypothetical sensitivity analysis requires a valid purchase price and expected monthly rent.",
        "vacancy_sensitivity": [],
        "rental_income_sensitivity": [],
        "interest_rate_sensitivity": [],
        "maintenance_cost_sensitivity": [],
        "scenario_comparison": [],
    }

    if metrics["yield_status"] == "calculated" and monthly_rent is not None:
        base_rent = float(monthly_rent)
        base_vac = float(payload.get("vacancy_rate_pct") or 0.0)
        base_maint = float(payload.get("monthly_maintenance_inr") or 0.0)
        base_emi_val = monthly_emi_for_cashflow if (not use_financing or financing_summary["financing_status"] == "computed") else 0.0

        def _run_case(r_val: float, v_val: float, m_val: float, e_val: float) -> Dict[str, Any]:
            return compute_investment_metrics(
                purchase_price_inr=purchase_price,
                monthly_rent_inr=r_val,
                registration_stamp_duty_inr=payload.get("registration_stamp_duty_inr"),
                brokerage_inr=payload.get("brokerage_inr"),
                furnishing_inr=payload.get("furnishing_inr"),
                other_acquisition_costs_inr=payload.get("other_acquisition_costs_inr"),
                vacancy_rate_pct=v_val,
                monthly_maintenance_inr=m_val,
                annual_property_tax_inr=payload.get("annual_property_tax_inr"),
                annual_insurance_and_repairs_inr=payload.get("annual_insurance_and_repairs_inr"),
                other_annual_operating_costs_inr=payload.get("other_annual_operating_costs_inr"),
                monthly_emi_inr=e_val,
            )

        vac_grid = sorted({0.0, 5.0, 10.0, 15.0, round(base_vac, 2)})
        vac_rows = []
        for vr in vac_grid:
            res_v = _run_case(base_rent, vr, base_maint, base_emi_val)
            vac_rows.append(
                {
                    "vacancy_rate_pct": vr,
                    "is_base": abs(vr - base_vac) < 1e-6,
                    "effective_annual_rent_inr": res_v["effective_annual_rental_income_inr"],
                    "net_rental_yield_pct": res_v["net_rental_yield_pct"],
                    "monthly_cash_flow_inr": res_v["monthly_cash_flow_inr"] if not (use_financing and financing_summary["financing_status"] != "computed") else None,
                    "annual_cash_flow_inr": res_v["annual_cash_flow_inr"] if not (use_financing and financing_summary["financing_status"] != "computed") else None,
                }
            )

        rent_rows = []
        for delta_pct in [-15.0, -10.0, 0.0, 10.0, 15.0]:
            r_sim = base_rent * (1.0 + delta_pct / 100.0)
            res_r = _run_case(r_sim, base_vac, base_maint, base_emi_val)
            rent_rows.append(
                {
                    "delta_pct": delta_pct,
                    "monthly_rent_inr": round(r_sim, 2),
                    "is_base": delta_pct == 0.0,
                    "gross_rental_yield_pct": res_r["gross_rental_yield_pct"],
                    "net_rental_yield_pct": res_r["net_rental_yield_pct"],
                    "monthly_cash_flow_inr": res_r["monthly_cash_flow_inr"] if not (use_financing and financing_summary["financing_status"] != "computed") else None,
                }
            )

        rate_rows = []
        if use_financing and financing_summary["financing_status"] == "computed":
            emi_info = financing_summary["emi_breakdown"]
            base_rate = float(emi_info["annual_interest_rate_pct"])
            loan_amt = float(emi_info["principal_inr"])
            tenure_yrs = int(emi_info["loan_tenure_years"])
            for bps in [-100, -50, 0, 50, 100, 200]:
                sim_rate = max(0.0, base_rate + bps / 100.0)
                sim_emi = compute_emi_breakdown(loan_amt, sim_rate, tenure_yrs)
                res_i = _run_case(base_rent, base_vac, base_maint, sim_emi["monthly_emi_inr"])
                rate_rows.append(
                    {
                        "delta_bps": bps,
                        "annual_interest_rate_pct": round(sim_rate, 2),
                        "is_base": bps == 0,
                        "monthly_emi_inr": sim_emi["monthly_emi_inr"],
                        "total_interest_inr": sim_emi["total_interest_inr"],
                        "monthly_cash_flow_inr": res_i["monthly_cash_flow_inr"],
                        "annual_cash_flow_inr": res_i["annual_cash_flow_inr"],
                    }
                )

        maint_rows = []
        for mult in [0.5, 1.0, 1.25, 1.5, 2.0]:
            m_sim = base_maint * mult
            res_m = _run_case(base_rent, base_vac, m_sim, base_emi_val)
            maint_rows.append(
                {
                    "multiplier": mult,
                    "monthly_maintenance_inr": round(m_sim, 2),
                    "is_base": mult == 1.0,
                    "annual_operating_expenses_inr": res_m["annual_operating_expenses_inr"],
                    "net_rental_yield_pct": res_m["net_rental_yield_pct"],
                    "annual_cash_flow_inr": res_m["annual_cash_flow_inr"] if not (use_financing and financing_summary["financing_status"] != "computed") else None,
                }
            )

        # Standard Hypothetical Stress / Base / Upside + any user custom scenarios
        scenarios_out: List[Dict[str, Any]] = []
        preset_defs = [
            ("Hypothetical Conservative Stress", base_rent * 0.90, min(100.0, base_vac + 5.0), base_maint * 1.2, 1.0),
            ("User Base Case", base_rent, base_vac, base_maint, 0.0),
            ("Hypothetical Optimistic Case", base_rent * 1.10, max(0.0, base_vac - 2.0), base_maint, -0.5),
        ]
        for s_name, s_rent, s_vac, s_maint, rate_delta in preset_defs:
            s_emi = base_emi_val
            s_rate_used = None
            if use_financing and financing_summary["financing_status"] == "computed":
                emi_info = financing_summary["emi_breakdown"]
                s_rate_used = max(0.0, float(emi_info["annual_interest_rate_pct"]) + rate_delta)
                s_emi = compute_emi_breakdown(float(emi_info["principal_inr"]), s_rate_used, int(emi_info["loan_tenure_years"]))["monthly_emi_inr"]
            res_s = _run_case(s_rent, s_vac, s_maint, s_emi)
            scenarios_out.append(
                {
                    "scenario_name": s_name,
                    "is_hypothetical_scenario": True,
                    "monthly_rent_inr": round(s_rent, 2),
                    "vacancy_rate_pct": round(s_vac, 2),
                    "monthly_maintenance_inr": round(s_maint, 2),
                    "annual_interest_rate_pct": round(s_rate_used, 2) if s_rate_used is not None else None,
                    "monthly_emi_inr": round(s_emi, 2) if (use_financing and financing_summary["financing_status"] == "computed") else None,
                    "gross_rental_yield_pct": res_s["gross_rental_yield_pct"],
                    "net_rental_yield_pct": res_s["net_rental_yield_pct"],
                    "monthly_cash_flow_inr": res_s["monthly_cash_flow_inr"] if not (use_financing and financing_summary["financing_status"] != "computed") else None,
                    "annual_cash_flow_inr": res_s["annual_cash_flow_inr"] if not (use_financing and financing_summary["financing_status"] != "computed") else None,
                }
            )

        for custom in payload.get("custom_scenarios") or []:
            c_rent = float(custom["monthly_rent_inr"]) if custom.get("monthly_rent_inr") is not None else base_rent
            c_vac = float(custom["vacancy_rate_pct"]) if custom.get("vacancy_rate_pct") is not None else base_vac
            c_maint = float(custom["monthly_maintenance_inr"]) if custom.get("monthly_maintenance_inr") is not None else base_maint
            c_emi = base_emi_val
            c_rate_used = None
            if use_financing and financing_summary["financing_status"] == "computed":
                emi_info = financing_summary["emi_breakdown"]
                c_rate_used = (
                    float(custom["annual_interest_rate_pct"])
                    if custom.get("annual_interest_rate_pct") is not None
                    else float(emi_info["annual_interest_rate_pct"])
                )
                c_emi = compute_emi_breakdown(float(emi_info["principal_inr"]), c_rate_used, int(emi_info["loan_tenure_years"]))["monthly_emi_inr"]
            res_c = _run_case(c_rent, c_vac, c_maint, c_emi)
            scenarios_out.append(
                {
                    "scenario_name": f"Custom: {custom['name']}",
                    "is_hypothetical_scenario": True,
                    "monthly_rent_inr": round(c_rent, 2),
                    "vacancy_rate_pct": round(c_vac, 2),
                    "monthly_maintenance_inr": round(c_maint, 2),
                    "annual_interest_rate_pct": round(c_rate_used, 2) if c_rate_used is not None else None,
                    "monthly_emi_inr": round(c_emi, 2) if (use_financing and financing_summary["financing_status"] == "computed") else None,
                    "gross_rental_yield_pct": res_c["gross_rental_yield_pct"],
                    "net_rental_yield_pct": res_c["net_rental_yield_pct"],
                    "monthly_cash_flow_inr": res_c["monthly_cash_flow_inr"] if not (use_financing and financing_summary["financing_status"] != "computed") else None,
                    "annual_cash_flow_inr": res_c["annual_cash_flow_inr"] if not (use_financing and financing_summary["financing_status"] != "computed") else None,
                }
            )

        sensitivities = {
            "available": True,
            "is_hypothetical_scenario": True,
            "note": (
                "All stress cases and scenario comparisons are hypothetical simulations holding all other parameters constant. "
                "They are NOT forecasts or guaranteed returns."
            ),
            "vacancy_sensitivity": vac_rows,
            "rental_income_sensitivity": rent_rows,
            "interest_rate_sensitivity": rate_rows,
            "maintenance_cost_sensitivity": maint_rows,
            "scenario_comparison": scenarios_out,
        }

    # Explicit human-readable disclosures & methodology summary
    assumptions_and_disclosures: List[str] = [
        f"Purchase price provenance: {price_origin_label} (₹{purchase_price:,.0f}).",
        f"Monthly rent provenance: {rent_origin_label}. No rental prices or yields are fabricated by the backend.",
    ]
    if metrics["excluded_cost_fields"]:
        assumptions_and_disclosures.append(
            "Calculations exclude un-supplied cost/vacancy inputs: "
            + ", ".join(metrics["excluded_cost_fields"])
            + "."
        )
    if metrics["net_yield_completeness"] != "complete":
        assumptions_and_disclosures.append(
            f"Net rental yield completeness status is '{metrics['net_yield_completeness']}' because one or more "
            "acquisition or recurring operating expenses were not provided."
        )
    if use_financing and financing_summary["financing_status"] != "computed":
        assumptions_and_disclosures.append(
            "Financing enabled but required loan/interest/tenure inputs are incomplete: "
            + ", ".join(financing_summary["missing_financing_fields"])
            + ". Financing-adjusted cash flow is withheld rather than assuming a loan rate."
        )

    return {
        "analysis_status": "calculated" if metrics["yield_status"] == "calculated" else "partial_missing_inputs",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "input_provenance": {
            "purchase_price_source": price_origin_label,
            "monthly_rent_source": rent_origin_label,
            "operating_expenses_source": "user_assumption",
            "financing_source": "user_assumption" if use_financing else "not_applied",
        },
        "valuation_estimate": valuation_meta,
        "metrics": metrics,
        "financing": financing_summary,
        "methodology": {
            "gross_rental_yield_formula": "(Expected Monthly Rent × 12) / Purchase Price × 100",
            "net_rental_yield_formula": "((Expected Monthly Rent × 12 × (1 - Vacancy%/100)) - Annual Operating Expenses) / Total Acquisition Cost × 100",
            "monthly_cash_flow_formula": "Effective Monthly Rent - Monthly Operating Expenses - Monthly Loan EMI",
            "annual_cash_flow_formula": "Monthly Cash Flow × 12",
            "total_acquisition_cost_formula": "Purchase Price + Stamp Duty & Registration + Brokerage + Furnishing + Other Acquisition Costs",
        },
        "sensitivities": sensitivities,
        "locality_context": context,
        "assumptions_and_disclosures": assumptions_and_disclosures,
        "disclaimer": FINANCIAL_DISCLAIMER,
    }
