"""Deterministic unit tests for Phase 4 Investment & Rental Yield formulas and edge cases."""

import pytest

from backend.app.services.investment import compute_emi_breakdown, compute_investment_metrics


def test_gross_and_net_yield_and_cash_flow_exact_formulas():
    # Purchase = 1,00,00,000 (1 Cr)
    # Acq costs = 6,00,000 stamp + 1,00,000 brokerage + 3,00,000 furnishing = 10,00,000 -> Total Acq = 1,10,00,000
    # Rent = 40,000/mo => Annual Gross = 4,80,000 => Gross Yield = 4,80,000 / 1,00,00,000 * 100 = 4.80%
    # Vacancy = 5% => Effective Annual Rent = 4,80,000 * 0.95 = 4,56,000 (Effective monthly = 38,000)
    # OpEx = 4,000/mo maint (48,000/yr) + 12,000 tax + 0 insurance = 60,000/yr (5,000/mo)
    # NOI = 4,56,000 - 60,000 = 3,96,000 => Net Yield = 3,96,000 / 1,10,00,000 * 100 = 3.60%
    # EMI = 50,000 => Monthly Cash Flow = 38,000 - 5,000 - 50,000 = -17,000 => Annual = -2,04,000
    res = compute_investment_metrics(
        purchase_price_inr=10_000_000.0,
        monthly_rent_inr=40_000.0,
        registration_stamp_duty_inr=600_000.0,
        brokerage_inr=100_000.0,
        furnishing_inr=300_000.0,
        other_acquisition_costs_inr=0.0,
        vacancy_rate_pct=5.0,
        monthly_maintenance_inr=4_000.0,
        annual_property_tax_inr=12_000.0,
        annual_insurance_and_repairs_inr=0.0,
        other_annual_operating_costs_inr=0.0,
        monthly_emi_inr=50_000.0,
    )

    assert res["yield_status"] == "calculated"
    assert res["acquisition_breakdown"]["total_acquisition_cost_inr"] == 11_000_000.0
    assert res["annual_gross_rental_income_inr"] == 480_000.0
    assert res["effective_annual_rental_income_inr"] == 456_000.0
    assert res["annual_operating_expenses_inr"] == 60_000.0
    assert res["net_operating_income_annual_inr"] == 396_000.0
    assert res["gross_rental_yield_pct"] == 4.8
    assert res["net_rental_yield_pct"] == 3.6
    assert res["net_yield_completeness"] == "complete"
    assert res["monthly_cash_flow_inr"] == -17_000.0
    assert res["annual_cash_flow_inr"] == -204_000.0
    assert res["excluded_cost_fields"] == []


def test_missing_rent_and_excluded_costs_disclosure():
    res = compute_investment_metrics(
        purchase_price_inr=8_000_000.0,
        monthly_rent_inr=None,
    )
    assert res["yield_status"] == "insufficient_inputs"
    assert res["missing_required_inputs"] == ["expected_monthly_rent_inr"]
    assert res["gross_rental_yield_pct"] is None
    assert res["net_rental_yield_pct"] is None
    assert res["monthly_cash_flow_inr"] is None
    assert res["net_yield_completeness"] == "incomplete_no_operating_or_acquisition_costs"
    assert "registration_stamp_duty_inr" in res["excluded_cost_fields"]
    assert "vacancy_rate_pct" in res["excluded_cost_fields"]


def test_zero_expenses_explicit_and_zero_purchase_price_rejected():
    with pytest.raises(ValueError):
        compute_investment_metrics(purchase_price_inr=0.0, monthly_rent_inr=25_000.0)

    with pytest.raises(ValueError):
        compute_investment_metrics(purchase_price_inr=-100.0, monthly_rent_inr=25_000.0)

    res = compute_investment_metrics(
        purchase_price_inr=10_000_000.0,
        monthly_rent_inr=30_000.0,
        monthly_maintenance_inr=0.0,
        annual_property_tax_inr=0.0,
        vacancy_rate_pct=0.0,
        registration_stamp_duty_inr=0.0,
    )
    assert res["gross_rental_yield_pct"] == 3.6
    assert res["net_rental_yield_pct"] == 3.6
    assert res["net_yield_completeness"] == "complete"


def test_emi_across_tenures_and_zero_rate_edge_case():
    emi_20 = compute_emi_breakdown(principal_inr=7_500_000.0, annual_interest_rate_pct=8.5, loan_tenure_years=20)
    emi_10 = compute_emi_breakdown(principal_inr=7_500_000.0, annual_interest_rate_pct=8.5, loan_tenure_years=10)
    emi_zero_rate = compute_emi_breakdown(principal_inr=1_200_000.0, annual_interest_rate_pct=0.0, loan_tenure_years=10)

    assert emi_20["total_months"] == 240
    assert emi_10["total_months"] == 120
    # Shorter tenure has higher monthly EMI but lower cumulative interest
    assert emi_10["monthly_emi_inr"] > emi_20["monthly_emi_inr"]
    assert emi_10["total_interest_inr"] < emi_20["total_interest_inr"]
    assert round(emi_20["first_month_interest_inr"] + emi_20["first_month_principal_inr"], 1) == round(
        emi_20["monthly_emi_inr"], 1
    )
    assert emi_zero_rate["monthly_emi_inr"] == 10_000.0
    assert emi_zero_rate["total_interest_inr"] == 0.0
