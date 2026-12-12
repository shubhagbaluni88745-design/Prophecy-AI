from datetime import date
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator, model_validator


class UserRegisterRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    full_name: str = Field(..., min_length=2, max_length=160)
    password: str = Field(..., min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def check_password_complexity(cls, v: str) -> str:
        has_alpha = any(ch.isalpha() for ch in v)
        has_digit = any(ch.isdigit() for ch in v)
        if not (has_alpha and has_digit):
            raise ValueError("Password must include both letters and numbers (minimum 8 characters).")
        return v


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(..., min_length=20, max_length=2048)


class UserLoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: Dict[str, Any]


class PropertyValuationRequest(BaseModel):
    state_id: Optional[int] = None
    city_id: Optional[int] = Field(default=None, ge=1)
    locality_id: Optional[int] = Field(default=None, ge=1)
    property_segment: str = Field(default="residential", pattern="^(residential|commercial)$")
    property_type: str = Field(default="apartment", pattern="^(apartment|builder_floor|independent_house|villa|plot)$")
    built_up_area_sqft: float = Field(..., gt=150, le=50000)
    carpet_area_sqft: Optional[float] = Field(default=None, gt=100, le=50000)
    bedrooms: Optional[int] = Field(default=3, ge=0, le=12)
    bathrooms: Optional[int] = Field(default=2, ge=0, le=12)
    property_age_years: float = Field(default=2.0, ge=0.0, le=100.0)
    floor_number: int = Field(default=3, ge=0, le=120)
    total_floors: int = Field(default=12, ge=1, le=120)
    parking_available: bool = True
    condition: str = Field(default="good", pattern="^(new|good|resale_fair)$")
    amenities: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("carpet_area_sqft")
    @classmethod
    def check_carpet_area(cls, v, info):
        built = info.data.get("built_up_area_sqft")
        if v is not None and built is not None and v > built:
            raise ValueError("carpet_area_sqft cannot exceed built_up_area_sqft")
        return v

    @field_validator("floor_number")
    @classmethod
    def check_floor(cls, v, info):
        total = info.data.get("total_floors")
        if total is not None and v > total:
            raise ValueError("floor_number cannot exceed total_floors")
        return v

    @model_validator(mode="after")
    def check_geography_present(self):
        if self.city_id is None and self.locality_id is None:
            raise ValueError("Either city_id or locality_id must be provided.")
        return self


class AlertCreateRequest(BaseModel):
    name: str = Field(..., min_length=3, max_length=180)
    city_id: Optional[int] = None
    locality_id: Optional[int] = None
    alert_type: str = Field(default="price_movement")
    condition_metric: str = Field(default="qoq_change_pct")
    condition_operator: str = Field(default=">", pattern="^(>|>=|<|<=)$")
    threshold_value: float = Field(..., ge=-100.0, le=1000000.0)


class AgentQueryRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=1200)
    session_id: Optional[str] = Field(default=None, max_length=80)
    mode: str = Field(default="research", pattern="^(research|operational)$")


class AnomalyStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(open|reviewed|dismissed)$")


class InvestmentScenarioInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    monthly_rent_inr: Optional[float] = Field(default=None, ge=0.0, le=50_000_000.0)
    vacancy_rate_pct: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    annual_interest_rate_pct: Optional[float] = Field(default=None, ge=0.0, le=40.0)
    monthly_maintenance_inr: Optional[float] = Field(default=None, ge=0.0, le=5_000_000.0)


class InvestmentAnalysisRequest(BaseModel):
    city_id: int = Field(..., ge=1)
    locality_id: Optional[int] = Field(default=None, ge=1)
    property_segment: str = Field(default="residential", pattern="^(residential|commercial)$")
    property_type: str = Field(
        default="apartment",
        pattern="^(apartment|builder_floor|independent_house|villa|plot)$",
    )
    built_up_area_sqft: Optional[float] = Field(default=None, gt=100, le=50000)

    # Acquisition pricing
    purchase_price_source: str = Field(default="user_input", pattern="^(user_input|valuation_estimate)$")
    purchase_price_inr: Optional[float] = Field(default=None, gt=0.0, le=10_000_000_000.0)

    # Optional property parameters used only when purchase_price_source == 'valuation_estimate'
    bedrooms: Optional[int] = Field(default=3, ge=0, le=12)
    bathrooms: Optional[int] = Field(default=2, ge=0, le=12)
    property_age_years: float = Field(default=2.0, ge=0.0, le=100.0)
    floor_number: int = Field(default=3, ge=0, le=120)
    total_floors: int = Field(default=12, ge=1, le=120)
    parking_available: bool = True
    condition: str = Field(default="good", pattern="^(new|good|resale_fair)$")

    # Acquisition transaction costs (optional user assumptions; omitted => excluded & disclosed)
    registration_stamp_duty_inr: Optional[float] = Field(default=None, ge=0.0, le=1_000_000_000.0)
    brokerage_inr: Optional[float] = Field(default=None, ge=0.0, le=1_000_000_000.0)
    furnishing_inr: Optional[float] = Field(default=None, ge=0.0, le=1_000_000_000.0)
    other_acquisition_costs_inr: Optional[float] = Field(default=None, ge=0.0, le=1_000_000_000.0)

    # Rental & operating expenses (user assumptions; omitted rent => insufficient_inputs)
    expected_monthly_rent_inr: Optional[float] = Field(default=None, ge=0.0, le=50_000_000.0)
    vacancy_rate_pct: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    monthly_maintenance_inr: Optional[float] = Field(default=None, ge=0.0, le=5_000_000.0)
    annual_property_tax_inr: Optional[float] = Field(default=None, ge=0.0, le=50_000_000.0)
    annual_insurance_and_repairs_inr: Optional[float] = Field(default=None, ge=0.0, le=50_000_000.0)
    other_annual_operating_costs_inr: Optional[float] = Field(default=None, ge=0.0, le=50_000_000.0)

    # Optional financing inputs (user assumptions)
    use_financing: bool = False
    down_payment_inr: Optional[float] = Field(default=None, ge=0.0, le=10_000_000_000.0)
    loan_amount_inr: Optional[float] = Field(default=None, ge=0.0, le=10_000_000_000.0)
    annual_interest_rate_pct: Optional[float] = Field(default=None, ge=0.0, le=40.0)
    loan_tenure_years: Optional[int] = Field(default=None, ge=1, le=40)

    # Optional user-defined hypothetical scenarios (up to 3)
    custom_scenarios: List[InvestmentScenarioInput] = Field(default_factory=list, max_length=3)

    @field_validator("floor_number")
    @classmethod
    def check_floor(cls, v, info):
        total = info.data.get("total_floors")
        if total is not None and v > total:
            raise ValueError("floor_number cannot exceed total_floors")
        return v

    @model_validator(mode="after")
    def check_purchase_or_valuation(self):
        if self.purchase_price_source == "user_input" and (
            self.purchase_price_inr is None or self.purchase_price_inr <= 0
        ):
            raise ValueError("purchase_price_inr must be provided (> 0) when purchase_price_source is 'user_input'.")
        if self.purchase_price_source == "valuation_estimate" and (
            self.built_up_area_sqft is None or self.built_up_area_sqft <= 100
        ):
            raise ValueError("built_up_area_sqft (> 100) is required when using platform valuation estimate.")
        return self


class ResearchReportRequest(BaseModel):
    report_type: str = Field(
        ...,
        pattern="^(city_market|locality_intelligence|property_valuation|forecast_analysis|locality_comparison|investment_yield|market_surveillance|market_scenario|operational_health)$",
    )
    city_id: Optional[int] = Field(default=None, ge=1)
    locality_id: Optional[int] = Field(default=None, ge=1)
    compare_locality_ids: List[int] = Field(default_factory=list, max_length=3)
    property_category: str = Field(
        default="apartment",
        pattern="^(apartment|builder_floor|independent_house|villa|plot)$",
    )
    property_segment: str = Field(default="residential", pattern="^(residential|commercial)$")
    horizon_months: int = Field(default=12)
    built_up_area_sqft: Optional[float] = Field(default=1500.0, gt=150.0, le=50000.0)
    purchase_price_inr: Optional[float] = Field(default=None, gt=0.0, le=10_000_000_000.0)
    expected_monthly_rent_inr: Optional[float] = Field(default=None, ge=0.0, le=50_000_000.0)
    scenario_assumptions: Optional[Dict[str, Any]] = None
    period: str = Field(default="last_24h", pattern="^(last_24h|last_7d|last_30d|custom)$")
    start_date: Optional[date] = None
    end_date: Optional[date] = None

    @model_validator(mode="after")
    def check_custom_dates(self):
        if self.period == "custom":
            if self.start_date is None or self.end_date is None:
                raise ValueError("start_date and end_date are required when period is 'custom'.")
            if self.start_date > self.end_date:
                raise ValueError("start_date cannot be after end_date.")
        return self

    @field_validator("horizon_months")
    @classmethod
    def check_report_horizon(cls, v: int) -> int:
        if v not in {3, 6, 12, 24, 36}:
            raise ValueError("horizon_months must be one of 3, 6, 12, 24, 36")
        return v


class ScenarioAssumptions(BaseModel):
    city_id: int = Field(..., ge=1)
    locality_id: Optional[int] = Field(default=None, ge=1)
    compare_locality_ids: List[int] = Field(default_factory=list, max_length=3)
    property_segment: str = Field(default="residential", pattern="^(residential|commercial)$")
    property_type: str = Field(
        default="apartment",
        pattern="^(apartment|builder_floor|independent_house|villa|plot)$",
    )
    horizon_months: int = Field(default=12)

    # Macroeconomic & market stress variables (explicit user assumptions)
    interest_rate_delta_bps: float = Field(default=0.0, ge=-400.0, le=500.0)
    property_demand_change_pct: float = Field(default=0.0, ge=-40.0, le=40.0)
    housing_supply_change_pct: float = Field(default=0.0, ge=-40.0, le=40.0)
    rental_demand_change_pct: float = Field(default=0.0, ge=-40.0, le=40.0)
    infra_delay_months: int = Field(default=0, ge=-24, le=60)
    operating_cost_change_pct: float = Field(default=0.0, ge=-30.0, le=60.0)
    inflation_delta_pct: float = Field(default=0.0, ge=-5.0, le=10.0)
    vacancy_rate_delta_pp: float = Field(default=0.0, ge=-15.0, le=30.0)
    locality_custom_adjustment_pct: float = Field(default=0.0, ge=-30.0, le=30.0)

    # Optional asset parameters (user assumptions for rental/cash-flow simulation)
    built_up_area_sqft: float = Field(default=1500.0, gt=150.0, le=50000.0)
    purchase_price_inr: Optional[float] = Field(default=None, gt=0.0, le=10_000_000_000.0)
    expected_monthly_rent_inr: Optional[float] = Field(default=None, ge=0.0, le=50_000_000.0)
    base_vacancy_rate_pct: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    monthly_maintenance_inr: Optional[float] = Field(default=None, ge=0.0, le=5_000_000.0)
    annual_property_tax_inr: Optional[float] = Field(default=None, ge=0.0, le=50_000_000.0)
    use_financing: bool = False
    down_payment_inr: Optional[float] = Field(default=None, ge=0.0, le=10_000_000_000.0)
    base_interest_rate_pct: Optional[float] = Field(default=None, ge=0.0, le=40.0)
    loan_tenure_years: Optional[int] = Field(default=None, ge=1, le=40)

    @field_validator("horizon_months")
    @classmethod
    def check_scenario_horizon(cls, v: int) -> int:
        if v not in {3, 6, 12, 24, 36}:
            raise ValueError("horizon_months must be one of 3, 6, 12, 24, 36")
        return v


class ScenarioRunRequest(BaseModel):
    scenario_name: str = Field(default="Custom Scenario", min_length=1, max_length=100)
    assumptions: ScenarioAssumptions
    include_comparison: bool = True


class ScenarioSaveRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    notes: str = Field(default="", max_length=500)
    assumptions: ScenarioAssumptions


class ScenarioUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    notes: Optional[str] = Field(default=None, max_length=500)
    assumptions: Optional[ScenarioAssumptions] = None


class UserPreferenceUpdateRequest(BaseModel):
    default_city_id: Optional[int] = Field(default=None, ge=1)
    default_locality_id: Optional[int] = Field(default=None, ge=1)
    preferred_property_category: str = Field(
        default="apartment",
        pattern="^(apartment|builder_floor|independent_house|villa|plot)$",
    )
    preferred_property_segment: str = Field(
        default="residential",
        pattern="^(residential|commercial)$",
    )
    preferred_theme: str = Field(default="navy", pattern="^(navy|slate)$")
    compact_density: bool = False
    notify_price_alerts: bool = True
    notify_drift_alerts: bool = True
    dashboard_widgets: Dict[str, bool] = Field(
        default_factory=lambda: {
            "watchlist": True,
            "alerts": True,
            "reports": True,
            "scenarios": True,
            "model_health": True,
        }
    )


class WatchlistAddRequest(BaseModel):
    locality_id: int = Field(..., ge=1)
    notes: str = Field(default="", max_length=240)


class SavedSearchCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    target_module: str = Field(
        default="explorer",
        pattern="^(explorer|market|forecasting|valuation|simulation|investment)$",
    )
    city_id: Optional[int] = Field(default=None, ge=1)
    locality_id: Optional[int] = Field(default=None, ge=1)
    property_category: str = Field(
        default="apartment",
        pattern="^(apartment|builder_floor|independent_house|villa|plot)$",
    )
    property_segment: str = Field(
        default="residential",
        pattern="^(residential|commercial)$",
    )
    filters: Dict[str, Any] = Field(default_factory=dict)


class SavedSearchUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    target_module: Optional[str] = Field(
        default=None,
        pattern="^(explorer|market|forecasting|valuation|simulation|investment)$",
    )
    city_id: Optional[int] = Field(default=None, ge=1)
    locality_id: Optional[int] = Field(default=None, ge=1)
    property_category: Optional[str] = Field(
        default=None,
        pattern="^(apartment|builder_floor|independent_house|villa|plot)$",
    )
    property_segment: Optional[str] = Field(
        default=None,
        pattern="^(residential|commercial)$",
    )
    filters: Optional[Dict[str, Any]] = None
