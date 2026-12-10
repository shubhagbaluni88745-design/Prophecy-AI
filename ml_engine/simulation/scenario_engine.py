from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.db.models import (
    City,
    EconomicIndicator,
    InfrastructureProject,
    Locality,
    MarketObservation,
    ModelEvaluation,
    ModelRegistry,
    State,
)
from backend.app.services.investment import compute_emi_breakdown, compute_investment_metrics
from data_engine.pipeline.trust_report import compute_data_trust_and_provenance_report
from ml_engine.forecasting.forecaster import generate_market_forecast
from ml_engine.valuation.predictor import estimate_property_valuation


SCENARIO_DISCLAIMER = (
    "HYPOTHETICAL SCENARIO SIMULATION — NOT A VERIFIED MARKET FACT OR FORECAST. "
    "Price adjustments reflect parameterized user stress assumptions overlaid on baseline historical or simulated "
    "data; interest-rate effects are non-universal across Indian micro-markets, and infrastructure completion "
    "or timing does not guarantee appreciation."
)


def _clamp(val: float, low: float, high: float) -> float:
    return max(low, min(high, val))


def _resolve_baseline_psf(
    db: Session,
    city_id: int,
    locality_id: Optional[int],
    obs_cat: str,
    prop_segment: str,
) -> Dict[str, Any]:
    obs_q = db.query(MarketObservation).filter(
        MarketObservation.city_id == city_id,
        MarketObservation.property_category == obs_cat,
        MarketObservation.property_segment == prop_segment,
        MarketObservation.observation_type == "asking_price",
        MarketObservation.validation_status == "validated",
    )
    if locality_id is not None:
        obs_q = obs_q.filter(MarketObservation.locality_id == locality_id)
    latest_obs = obs_q.order_by(desc(MarketObservation.period_date)).first()

    loc_obj = db.query(Locality).filter(Locality.id == locality_id).first() if locality_id else None
    if latest_obs:
        return {
            "available": True,
            "psf": float(latest_obs.median_price_sqft_inr),
            "period": latest_obs.period_date.isoformat(),
            "data_origin": latest_obs.data_origin,
            "is_synthetic": bool(latest_obs.is_synthetic),
        }
    if loc_obj and loc_obj.median_price_sqft_inr and prop_segment == "residential":
        return {
            "available": True,
            "psf": float(loc_obj.median_price_sqft_inr),
            "period": None,
            "data_origin": loc_obj.data_availability_status,
            "is_synthetic": "demonstration" in loc_obj.data_availability_status or "partial" in loc_obj.data_availability_status,
        }
    return {"available": False, "psf": None, "period": None, "data_origin": "unavailable", "is_synthetic": False}


def _compute_price_factor_breakdown(
    assumptions: Dict[str, Any],
    infra_projects_count: int,
) -> Dict[str, Any]:
    """
    Transparent, parameterized heuristic stress attribution for hypothetical price adjustments.
    Clearly separated from direct mathematical rental/EMI formulas.
    """
    rate_bps = float(assumptions.get("interest_rate_delta_bps") or 0.0)
    prop_dem = float(assumptions.get("property_demand_change_pct") or 0.0)
    sup_chg = float(assumptions.get("housing_supply_change_pct") or 0.0)
    infl_chg = float(assumptions.get("inflation_delta_pct") or 0.0)
    infra_delay = int(assumptions.get("infra_delay_months") or 0)
    loc_custom = float(assumptions.get("locality_custom_adjustment_pct") or 0.0)

    rate_impact = round(-0.012 * rate_bps, 2)  # -1.20% per +100 bps hike
    demand_impact = round(0.28 * prop_dem, 2)
    supply_impact = round(-0.18 * sup_chg, 2)
    inflation_impact = round(0.35 * infl_chg, 2)

    if infra_projects_count > 0:
        eff_delay = int(_clamp(float(infra_delay), -24.0, 36.0))
        infra_impact = round(-0.15 * eff_delay, 2)
        infra_note = f"Assumes timing repricing across {infra_projects_count} tracked project(s); non-causal hypothesis."
    else:
        infra_impact = 0.0
        infra_note = "No tracked infrastructure projects in scope; infrastructure timing impact held at 0.0%."

    custom_impact = round(loc_custom, 2)

    raw_total = rate_impact + demand_impact + supply_impact + inflation_impact + infra_impact + custom_impact
    clamped_total = round(_clamp(raw_total, -45.0, 45.0), 2)

    factors = [
        {
            "variable": "interest_rate_delta_bps",
            "label": "Interest Rate Affordability Shock",
            "input_display": f"{rate_bps:+.0f} bps",
            "impact_pct": rate_impact,
            "calculation_type": "model_heuristic_assumption",
            "note": "Assumes -1.20% pricing pressure per +100 bps rate increase (non-universal).",
        },
        {
            "variable": "property_demand_change_pct",
            "label": "Property Demand Shift",
            "input_display": f"{prop_dem:+.1f}%",
            "impact_pct": demand_impact,
            "calculation_type": "model_heuristic_assumption",
            "note": "0.28x demand-elasticity multiplier.",
        },
        {
            "variable": "housing_supply_change_pct",
            "label": "Housing Supply Shift",
            "input_display": f"{sup_chg:+.1f}%",
            "impact_pct": supply_impact,
            "calculation_type": "model_heuristic_assumption",
            "note": "-0.18x new inventory absorption offset.",
        },
        {
            "variable": "inflation_delta_pct",
            "label": "Inflation / Construction Pass-Through",
            "input_display": f"{infl_chg:+.1f} pp",
            "impact_pct": inflation_impact,
            "calculation_type": "model_heuristic_assumption",
            "note": "0.35x replacement-cost inflation pass-through.",
        },
        {
            "variable": "infra_delay_months",
            "label": "Infrastructure Timeline Shift",
            "input_display": f"{infra_delay:+d} months",
            "impact_pct": infra_impact,
            "calculation_type": "model_heuristic_assumption",
            "note": infra_note,
        },
        {
            "variable": "locality_custom_adjustment_pct",
            "label": "Locality Micro-Market Assumption",
            "input_display": f"{loc_custom:+.1f}%",
            "impact_pct": custom_impact,
            "calculation_type": "user_assumption",
            "note": "Direct user micro-market override.",
        },
    ]

    net_pressure = round(prop_dem - sup_chg, 2)
    if net_pressure >= 5.0:
        ds_regime = "demand_excess_hypothetical"
    elif net_pressure <= -5.0:
        ds_regime = "oversupply_pressure_hypothetical"
    else:
        ds_regime = "balanced_hypothetical"

    return {
        "raw_price_adjustment_pct": round(raw_total, 2),
        "net_price_adjustment_pct": clamped_total,
        "was_clamped": abs(raw_total - clamped_total) > 1e-6,
        "demand_supply_balance_pct": net_pressure,
        "demand_supply_regime": ds_regime,
        "factors": factors,
    }


def _evaluate_single_case(
    assumptions: Dict[str, Any],
    anchor_psf: float,
    infra_projects_count: int,
) -> Dict[str, Any]:
    """Evaluates both heuristic PSF impact and exact mathematical yield/cash-flow metrics for one assumption set."""
    p_breakdown = _compute_price_factor_breakdown(assumptions, infra_projects_count)
    adj_pct = p_breakdown["net_price_adjustment_pct"]
    projected_psf = round(max(500.0, anchor_psf * (1.0 + adj_pct / 100.0)), 2)
    psf_delta = round(projected_psf - anchor_psf, 2)

    area = float(assumptions.get("built_up_area_sqft") or 1500.0)
    raw_price = assumptions.get("purchase_price_inr")
    base_purchase = float(raw_price) if raw_price else round(anchor_psf * area, 2)
    scenario_purchase = round(base_purchase * (1.0 + adj_pct / 100.0), 2)

    raw_rent = assumptions.get("expected_monthly_rent_inr")
    rent_dem_pct = float(assumptions.get("rental_demand_change_pct") or 0.0)
    opex_chg_pct = float(assumptions.get("operating_cost_change_pct") or 0.0)
    vac_delta_pp = float(assumptions.get("vacancy_rate_delta_pp") or 0.0)
    rate_delta_bps = float(assumptions.get("interest_rate_delta_bps") or 0.0)

    fin_available = False
    base_fin = None
    scen_fin = None
    base_emi = None
    scen_emi = None
    fin_note = "Expected monthly rent was not provided; yields and cash flows are withheld cleanly."

    if raw_rent is not None:
        fin_available = True
        fin_note = "Direct mathematical rental yield & cash-flow formulas reusing Phase 4 engine."
        base_rent = float(raw_rent)
        scen_rent = round(base_rent * max(0.20, 1.0 + (rent_dem_pct * 0.45) / 100.0), 2)

        base_vac = float(assumptions.get("base_vacancy_rate_pct") or 0.0)
        scen_vac = round(_clamp(base_vac + vac_delta_pp, 0.0, 100.0), 2)

        base_maint = assumptions.get("monthly_maintenance_inr")
        scen_maint = (
            round(float(base_maint) * max(0.0, 1.0 + opex_chg_pct / 100.0), 2)
            if base_maint is not None
            else None
        )
        base_tax = assumptions.get("annual_property_tax_inr")
        scen_tax = (
            round(float(base_tax) * max(0.0, 1.0 + opex_chg_pct / 100.0), 2)
            if base_tax is not None
            else None
        )

        use_fin = bool(assumptions.get("use_financing"))
        base_rate = assumptions.get("base_interest_rate_pct")
        tenure = assumptions.get("loan_tenure_years")
        dp = assumptions.get("down_payment_inr")

        base_emi_val = 0.0
        scen_emi_val = 0.0
        if use_fin and base_rate is not None and tenure is not None:
            down_amt = float(dp) if dp is not None else round(base_purchase * 0.25, 2)
            base_loan = max(0.0, base_purchase - down_amt)
            scen_loan = max(0.0, scenario_purchase - down_amt)
            base_emi = compute_emi_breakdown(base_loan, float(base_rate), int(tenure))
            scen_rate = max(0.0, float(base_rate) + rate_delta_bps / 100.0)
            scen_emi = compute_emi_breakdown(scen_loan, scen_rate, int(tenure))
            base_emi_val = base_emi["monthly_emi_inr"]
            scen_emi_val = scen_emi["monthly_emi_inr"]

        base_fin = compute_investment_metrics(
            purchase_price_inr=base_purchase,
            monthly_rent_inr=base_rent,
            vacancy_rate_pct=base_vac if assumptions.get("base_vacancy_rate_pct") is not None else None,
            monthly_maintenance_inr=float(base_maint) if base_maint is not None else None,
            annual_property_tax_inr=float(base_tax) if base_tax is not None else None,
            monthly_emi_inr=base_emi_val,
        )
        scen_fin = compute_investment_metrics(
            purchase_price_inr=scenario_purchase,
            monthly_rent_inr=scen_rent,
            vacancy_rate_pct=scen_vac,
            monthly_maintenance_inr=scen_maint,
            annual_property_tax_inr=scen_tax,
            monthly_emi_inr=scen_emi_val,
        )

    return {
        "anchor_psf_inr": round(anchor_psf, 2),
        "projected_psf_inr": projected_psf,
        "psf_delta_inr": psf_delta,
        "price_adjustment_pct": adj_pct,
        "base_purchase_price_inr": base_purchase,
        "scenario_purchase_price_inr": scenario_purchase,
        "price_factor_breakdown": p_breakdown,
        "financial_outputs": {
            "available": fin_available,
            "calculation_type": "direct_mathematical_formula",
            "note": fin_note,
            "baseline_metrics": base_fin,
            "scenario_metrics": scen_fin,
            "baseline_emi": base_emi,
            "scenario_emi": scen_emi,
            "gross_yield_delta_pp": (
                round(scen_fin["gross_rental_yield_pct"] - base_fin["gross_rental_yield_pct"], 2)
                if (fin_available and scen_fin and base_fin)
                else None
            ),
            "net_yield_delta_pp": (
                round(scen_fin["net_rental_yield_pct"] - base_fin["net_rental_yield_pct"], 2)
                if (fin_available and scen_fin and base_fin)
                else None
            ),
            "monthly_cash_flow_delta_inr": (
                round(scen_fin["monthly_cash_flow_inr"] - base_fin["monthly_cash_flow_inr"], 2)
                if (fin_available and scen_fin and base_fin)
                else None
            ),
        },
    }


def run_market_scenario_simulation(
    db: Session,
    assumptions: Dict[str, Any],
    scenario_name: str = "Custom Scenario",
    include_comparison: bool = True,
) -> Dict[str, Any]:
    """
    Phase 7 Scenario-Based Market Simulation Engine.
    Combines Engine A/B baselines, Phase 4 yield math, verified geography/infrastructure,
    single-factor sensitivities, and Baseline/Conservative/Optimistic/Custom comparisons.
    """
    city_id = int(assumptions["city_id"])
    locality_id = assumptions.get("locality_id")
    prop_type = assumptions.get("property_type", "apartment")
    obs_cat = prop_type if prop_type in {"apartment", "builder_floor"} else "apartment"
    prop_seg = assumptions.get("property_segment", "residential")
    horizon = int(assumptions.get("horizon_months", 12))

    city_row = (
        db.query(City, State)
        .join(State, City.state_id == State.id)
        .filter(City.id == city_id)
        .first()
    )
    if not city_row:
        raise ValueError(f"City id={city_id} not found.")
    city, state = city_row

    loc: Optional[Locality] = None
    if locality_id is not None:
        loc = db.query(Locality).filter(Locality.id == locality_id).first()
        if not loc:
            raise ValueError(f"Locality id={locality_id} not found.")
        if loc.city_id != city.id:
            raise ValueError(f"Locality '{loc.name}' does not belong to city '{city.name}'.")

    baseline_info = _resolve_baseline_psf(db, city.id, loc.id if loc else None, obs_cat, prop_seg)

    # Check tracked infrastructure & macro indicators
    infra_q = db.query(InfrastructureProject).filter(InfrastructureProject.city_id == city.id)
    if loc is not None:
        loc_infra = infra_q.filter(
            (InfrastructureProject.locality_id == loc.id) | (InfrastructureProject.locality_id.is_(None))
        ).all()
        infra_list = loc_infra if loc_infra else infra_q.all()
    else:
        infra_list = infra_q.all()
    infra_count = len(infra_list)

    trust = compute_data_trust_and_provenance_report(db)
    freshness = trust.get("freshness_summary") or {}

    if not baseline_info["available"] or baseline_info["psf"] is None:
        return {
            "simulation_status": "unavailable",
            "is_hypothetical_scenario": True,
            "scenario_name": scenario_name,
            "unavailable_reason": (
                f"Scenario simulation unavailable for {loc.name if loc else city.name} ({prop_seg}/{prop_type}): "
                "no validated historical asking observations or baseline locality price records exist."
            ),
            "geography": {
                "city_id": city.id,
                "city_name": city.name,
                "state_name": state.name,
                "locality_id": loc.id if loc else None,
                "locality_name": loc.name if loc else None,
                "data_availability_status": loc.data_availability_status if loc else city.data_availability_status,
            },
            "data_freshness": freshness,
            "disclaimer": SCENARIO_DISCLAIMER,
        }

    # Integrate Engine B (Forecasting) if data suffices; otherwise cleanly anchor on observed baseline PSF
    fc = generate_market_forecast(
        db=db,
        city_id=city.id,
        locality_id=loc.id if loc else None,
        property_category=obs_cat,
        property_segment=prop_seg,
        horizon_months=horizon,
    )
    forecast_available = fc.get("forecast_status") == "available" and bool(fc.get("forecast"))
    if forecast_available:
        anchor_psf = float(fc["forecast"][-1]["predicted_median_psf"])
        anchor_basis = "simulated_forecast_anchor"
    else:
        anchor_psf = float(baseline_info["psf"])
        anchor_basis = "observed_baseline_only_forecast_unavailable"

    # Check Engine A valuation model metadata for traceability
    val_model = (
        db.query(ModelRegistry)
        .filter(ModelRegistry.engine_type == "valuation", ModelRegistry.status == "production")
        .first()
    )
    val_info = None
    if loc is not None and val_model is not None:
        val_out = estimate_property_valuation(
            db,
            {
                "city_id": city.id,
                "locality_id": loc.id,
                "property_segment": prop_seg,
                "property_type": prop_type,
                "built_up_area_sqft": float(assumptions.get("built_up_area_sqft") or 1500.0),
            },
        )
        if val_out.get("valuation_status") == "available":
            val_info = {
                "estimated_value_inr": val_out["estimated_value_inr"],
                "estimated_psf_inr": val_out["estimated_price_per_sqft_inr"],
                "model_name": val_out["model_info"]["model_name"],
                "version": val_out["model_info"]["version"],
            }

    # Core Scenario Evaluation
    custom_eval = _evaluate_single_case(assumptions, anchor_psf, infra_count)

    # Single-Variable Sensitivity Decomposition (each factor isolated from baseline 0)
    sensitivity_vars = [
        ("interest_rate_delta_bps", "Interest Rate Shock"),
        ("property_demand_change_pct", "Property Demand"),
        ("housing_supply_change_pct", "Housing Supply"),
        ("rental_demand_change_pct", "Rental Demand"),
        ("infra_delay_months", "Infrastructure Timing"),
        ("operating_cost_change_pct", "Operating Costs"),
        ("inflation_delta_pct", "Inflation"),
        ("vacancy_rate_delta_pp", "Vacancy Rate"),
        ("locality_custom_adjustment_pct", "Locality Override"),
    ]
    sensitivity_items = []
    for var_key, var_label in sensitivity_vars:
        iso_assump = {**assumptions}
        for k, _ in sensitivity_vars:
            iso_assump[k] = 0 if k == "infra_delay_months" else 0.0
        iso_assump[var_key] = assumptions.get(var_key, 0.0)
        iso_res = _evaluate_single_case(iso_assump, anchor_psf, infra_count)
        sensitivity_items.append(
            {
                "variable": var_key,
                "label": var_label,
                "input_value": assumptions.get(var_key, 0.0),
                "psf_delta_inr": iso_res["psf_delta_inr"],
                "price_adjustment_pct": iso_res["price_adjustment_pct"],
                "net_yield_delta_pp": iso_res["financial_outputs"]["net_yield_delta_pp"],
                "monthly_cash_flow_delta_inr": iso_res["financial_outputs"]["monthly_cash_flow_delta_inr"],
            }
        )
    sensitivity_items.sort(key=lambda x: abs(x["price_adjustment_pct"]), reverse=True)

    # Scenario Comparison Matrix: Baseline vs Conservative Stress vs Optimistic Case vs User Custom
    comparison_rows: List[Dict[str, Any]] = []
    if include_comparison:
        zero_base = {
            **assumptions,
            "interest_rate_delta_bps": 0.0,
            "property_demand_change_pct": 0.0,
            "housing_supply_change_pct": 0.0,
            "rental_demand_change_pct": 0.0,
            "infra_delay_months": 0,
            "operating_cost_change_pct": 0.0,
            "inflation_delta_pct": 0.0,
            "vacancy_rate_delta_pp": 0.0,
            "locality_custom_adjustment_pct": 0.0,
        }
        conservative = {
            **zero_base,
            "interest_rate_delta_bps": 125.0,
            "property_demand_change_pct": -10.0,
            "housing_supply_change_pct": 8.0,
            "rental_demand_change_pct": -8.0,
            "infra_delay_months": 12 if infra_count > 0 else 0,
            "operating_cost_change_pct": 15.0,
            "inflation_delta_pct": 1.5,
            "vacancy_rate_delta_pp": 4.0,
        }
        optimistic = {
            **zero_base,
            "interest_rate_delta_bps": -75.0,
            "property_demand_change_pct": 10.0,
            "housing_supply_change_pct": -5.0,
            "rental_demand_change_pct": 8.0,
            "infra_delay_months": -3 if infra_count > 0 else 0,
            "operating_cost_change_pct": -5.0,
            "inflation_delta_pct": -0.5,
            "vacancy_rate_delta_pp": -2.0,
        }

        cases = [
            ("Baseline Conditions", "baseline", zero_base),
            ("Hypothetical Conservative Stress", "conservative_preset", conservative),
            ("Hypothetical Optimistic Case", "optimistic_preset", optimistic),
            (scenario_name, "custom_user_scenario", assumptions),
        ]
        for label, kind, case_assump in cases:
            ev = _evaluate_single_case(case_assump, anchor_psf, infra_count)
            fin = ev["financial_outputs"]
            sm = fin["scenario_metrics"] or {}
            comparison_rows.append(
                {
                    "scenario_label": label,
                    "scenario_kind": kind,
                    "is_hypothetical_scenario": True,
                    "assumptions_summary": {
                        "interest_rate_delta_bps": case_assump.get("interest_rate_delta_bps", 0.0),
                        "property_demand_change_pct": case_assump.get("property_demand_change_pct", 0.0),
                        "housing_supply_change_pct": case_assump.get("housing_supply_change_pct", 0.0),
                        "rental_demand_change_pct": case_assump.get("rental_demand_change_pct", 0.0),
                        "infra_delay_months": case_assump.get("infra_delay_months", 0),
                        "operating_cost_change_pct": case_assump.get("operating_cost_change_pct", 0.0),
                        "vacancy_rate_delta_pp": case_assump.get("vacancy_rate_delta_pp", 0.0),
                    },
                    "projected_psf_inr": ev["projected_psf_inr"],
                    "psf_delta_inr": ev["psf_delta_inr"],
                    "price_adjustment_pct": ev["price_adjustment_pct"],
                    "gross_rental_yield_pct": sm.get("gross_rental_yield_pct"),
                    "net_rental_yield_pct": sm.get("net_rental_yield_pct"),
                    "monthly_cash_flow_inr": sm.get("monthly_cash_flow_inr"),
                }
            )

    # Locality-level scenario spread for up to 3 localities (synchronized with Leaflet Map)
    comp_ids = list(dict.fromkeys(assumptions.get("compare_locality_ids") or []))
    if loc is not None and loc.id not in comp_ids:
        comp_ids = [loc.id] + comp_ids[:2]
    if comp_ids:
        map_locs = db.query(Locality).filter(Locality.id.in_(comp_ids[:3])).all()
    else:
        map_locs = db.query(Locality).filter(Locality.city_id == city.id).order_by(Locality.data_coverage_score.desc()).limit(3).all()

    locality_scenarios: List[Dict[str, Any]] = []
    for ml in map_locs:
        ml_base = _resolve_baseline_psf(db, ml.city_id, ml.id, obs_cat, prop_seg)
        if ml_base["available"] and ml_base["psf"] is not None:
            ml_infra_cnt = db.query(InfrastructureProject).filter(
                (InfrastructureProject.locality_id == ml.id) | (InfrastructureProject.city_id == ml.city_id)
            ).count()
            ml_eval = _evaluate_single_case(assumptions, float(ml_base["psf"]), ml_infra_cnt)
            locality_scenarios.append(
                {
                    "locality_id": ml.id,
                    "locality_name": ml.name,
                    "latitude": ml.latitude,
                    "longitude": ml.longitude,
                    "baseline_psf_inr": ml_eval["anchor_psf_inr"],
                    "scenario_psf_inr": ml_eval["projected_psf_inr"],
                    "psf_delta_inr": ml_eval["psf_delta_inr"],
                    "price_adjustment_pct": ml_eval["price_adjustment_pct"],
                    "data_origin": ml_base["data_origin"],
                    "is_synthetic": ml_base["is_synthetic"],
                }
            )

    # Economic reference context (explicitly synthetic_demo macro indicators — not auto-injected)
    econ_rows = db.query(EconomicIndicator).order_by(desc(EconomicIndicator.period_date)).limit(4).all()
    macro_refs = []
    seen_codes = set()
    for er in econ_rows:
        if er.indicator_code not in seen_codes:
            seen_codes.add(er.indicator_code)
            macro_refs.append(
                {
                    "name": er.indicator_name,
                    "value": er.value,
                    "unit": er.unit,
                    "period_date": er.period_date.isoformat(),
                    "data_origin": er.data_origin,
                    "is_synthetic": er.is_synthetic,
                }
            )

    limitations: List[str] = [
        "All scenario outputs are hypothetical sensitivity explorations — NOT actual observations or guaranteed market forecasts.",
        "Interest-rate and macro shocks use parameterized stress elasticities and vary across cities/micro-markets.",
        "Model baselines originate from synthetic_demo pilot datasets where curated/live feeds are unavailable.",
    ]
    if not forecast_available:
        limitations.append(
            f"Time-series forecast anchor unavailable ({fc.get('reason', 'insufficient history')}); scenario overlaid on latest observed baseline PSF instead."
        )
    if infra_count == 0 and int(assumptions.get("infra_delay_months") or 0) != 0:
        limitations.append(
            "No tracked infrastructure projects exist for this city/locality; infrastructure timing impact was held at 0.0%."
        )
    if custom_eval["price_factor_breakdown"]["was_clamped"]:
        limitations.append("Extreme combined assumptions were clamped to [-45%, +45%] total PSF bound for numerical stability.")

    return {
        "simulation_status": "simulated",
        "is_hypothetical_scenario": True,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scenario_name": scenario_name,
        "geography": {
            "city_id": city.id,
            "city_name": city.name,
            "state_name": state.name,
            "locality_id": loc.id if loc else None,
            "locality_name": loc.name if loc else None,
            "data_availability_status": loc.data_availability_status if loc else city.data_availability_status,
        },
        "assumptions": assumptions,
        "baseline_anchor": {
            "anchor_basis": anchor_basis,
            "horizon_months": horizon,
            "observed_baseline_psf_inr": round(float(baseline_info["psf"]), 2),
            "observed_period": baseline_info["period"],
            "forecast_available": forecast_available,
            "forecast_baseline_psf_inr": round(anchor_psf, 2) if forecast_available else None,
            "forecast_model_info": fc.get("model_info") if forecast_available else None,
            "valuation_model_info": val_info,
            "data_origin": baseline_info["data_origin"],
            "is_synthetic": baseline_info["is_synthetic"],
            "infrastructure_projects_count": infra_count,
        },
        "scenario_outputs": custom_eval,
        "sensitivity_decomposition": sensitivity_items,
        "scenario_comparison": comparison_rows,
        "overall_ranking_applied": False,
        "locality_scenarios": locality_scenarios,
        "macro_reference": macro_refs,
        "data_freshness": freshness,
        "limitations": limitations,
        "disclaimer": SCENARIO_DISCLAIMER,
    }
