"""Deterministic unit tests for Phase 7 scenario simulation formulas and guardrails."""

from ml_engine.simulation.scenario_engine import _compute_price_factor_breakdown


def test_individual_scenario_factors_and_zero_infra_guardrail():
    base = {
        "interest_rate_delta_bps": 100.0,
        "property_demand_change_pct": 0.0,
        "housing_supply_change_pct": 0.0,
        "inflation_delta_pct": 0.0,
        "infra_delay_months": 12,
        "locality_custom_adjustment_pct": 0.0,
    }
    with_infra = _compute_price_factor_breakdown(base, infra_projects_count=2)
    without_infra = _compute_price_factor_breakdown(base, infra_projects_count=0)

    # +100 bps => -1.20%; +12m delay with tracked infra => -1.80%; combined = -3.00%
    assert with_infra["net_price_adjustment_pct"] == -3.0

    # With 0 tracked infra projects, infra delay impact MUST stay 0.0%
    infra_item = next(f for f in without_infra["factors"] if f["variable"] == "infra_delay_months")
    assert infra_item["impact_pct"] == 0.0
    assert without_infra["net_price_adjustment_pct"] == -1.2


def test_combined_clamping_and_demand_supply_regime():
    extreme = {
        "interest_rate_delta_bps": -400.0,
        "property_demand_change_pct": 40.0,
        "housing_supply_change_pct": -40.0,
        "inflation_delta_pct": 10.0,
        "infra_delay_months": -24,
        "locality_custom_adjustment_pct": 30.0,
    }
    res = _compute_price_factor_breakdown(extreme, infra_projects_count=1)
    assert res["was_clamped"] is True
    assert res["net_price_adjustment_pct"] == 45.0
    assert res["demand_supply_regime"] == "demand_excess_hypothetical"
