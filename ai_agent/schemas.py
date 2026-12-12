from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator


class AgentCitation(BaseModel):
    source: str
    data_origin: str
    verification_status: Optional[str] = None
    observation_period: Optional[str] = None
    timestamp: Optional[str] = None
    url: Optional[str] = None
    note: str = ""


class ToolCallTrace(BaseModel):
    tool_name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)
    status: str = "success"
    summary: str = ""


class AgentStructuredResponse(BaseModel):
    intent: str
    answer_markdown: str
    key_findings: List[str] = Field(default_factory=list)
    tools_executed: List[ToolCallTrace] = Field(default_factory=list)
    research_steps: List[Dict[str, Any]] = Field(default_factory=list)
    citations: List[AgentCitation] = Field(default_factory=list)
    source_discrepancies: List[str] = Field(default_factory=list)
    data_freshness: str
    model_info: Optional[Dict[str, Any]] = None
    limitations: List[str] = Field(default_factory=list)
    refusal_or_caution: Optional[str] = None
    clarification_needed: Optional[str] = None
    suggested_follow_ups: List[str] = Field(default_factory=list)
    session_id: str
    conversation_turn: int = 1
    synthesis_mode: str = "deterministic_evidence_synthesis"
    active_context: Dict[str, Any] = Field(default_factory=dict)


# Controlled Pydantic Tool Input Schemas
class CityLocalitySearchInput(BaseModel):
    query: Optional[str] = Field(default=None, max_length=120)
    city_name: Optional[str] = Field(default=None, max_length=80)
    state_name: Optional[str] = Field(default=None, max_length=80)
    limit: int = Field(default=15, ge=1, le=120)


class MarketObservationsInput(BaseModel):
    city_name: Optional[str] = Field(default=None, max_length=80)
    locality_name: Optional[str] = Field(default=None, max_length=100)
    property_category: str = Field(default="apartment", pattern="^(apartment|builder_floor|independent_house|villa|plot)$")
    property_segment: str = Field(default="residential", pattern="^(residential|commercial)$")
    limit: int = Field(default=12, ge=1, le=24)


class OfficialIndicesInput(BaseModel):
    city_name: Optional[str] = Field(default=None, max_length=80)


class LocalityInfoInput(BaseModel):
    locality_name: Optional[str] = Field(default=None, max_length=100)
    city_name: Optional[str] = Field(default=None, max_length=80)


class PropertyValuationToolInput(BaseModel):
    locality_name: Optional[str] = Field(default=None, max_length=100)
    city_name: Optional[str] = Field(default=None, max_length=80)
    property_segment: str = Field(default="residential", pattern="^(residential|commercial)$")
    property_type: str = Field(default="apartment", pattern="^(apartment|builder_floor|independent_house|villa|plot)$")
    built_up_area_sqft: float = Field(default=1500.0, gt=150.0, le=50000.0)
    bedrooms: int = Field(default=3, ge=0, le=12)
    bathrooms: int = Field(default=2, ge=0, le=12)
    property_age_years: float = Field(default=3.0, ge=0.0, le=100.0)


class ForecastToolInput(BaseModel):
    locality_name: Optional[str] = Field(default=None, max_length=100)
    city_name: Optional[str] = Field(default=None, max_length=80)
    property_category: str = Field(default="apartment", pattern="^(apartment|builder_floor)$")
    property_segment: str = Field(default="residential", pattern="^(residential|commercial)$")
    observation_type: str = Field(default="asking_price", pattern="^(asking_price|registered_transaction)$")
    horizon_months: int = Field(default=12)

    @field_validator("horizon_months")
    @classmethod
    def check_horizon(cls, v: int) -> int:
        if v not in {3, 6, 12, 24, 36}:
            raise ValueError("horizon_months must be one of 3, 6, 12, 24, 36")
        return v


class InfraNewsSearchInput(BaseModel):
    query_text: Optional[str] = Field(default=None, max_length=120)
    city_name: Optional[str] = Field(default=None, max_length=80)
    locality_name: Optional[str] = Field(default=None, max_length=100)
    limit: int = Field(default=6, ge=1, le=15)


class CompareGeographiesInput(BaseModel):
    entity_a: str = Field(..., min_length=2, max_length=100)
    entity_b: str = Field(..., min_length=2, max_length=100)


class CompareLocalitiesInput(BaseModel):
    locality_a: str = Field(..., min_length=2, max_length=100)
    locality_b: str = Field(..., min_length=2, max_length=100)


class MarketReportToolInput(BaseModel):
    city_name: str = Field(default="Noida", min_length=2, max_length=80)


class SurveillanceIntelligenceInput(BaseModel):
    city_name: Optional[str] = Field(default=None, max_length=80)
    locality_name: Optional[str] = Field(default=None, max_length=100)
    radius_km: float = Field(default=12.0, ge=1.0, le=50.0)


class InvestmentYieldToolInput(BaseModel):
    city_name: Optional[str] = Field(default=None, max_length=80)
    locality_name: Optional[str] = Field(default=None, max_length=100)
    purchase_price_inr: Optional[float] = Field(default=None, gt=0.0, le=10_000_000_000.0)
    expected_monthly_rent_inr: Optional[float] = Field(default=None, ge=0.0, le=50_000_000.0)
    vacancy_rate_pct: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    property_type: str = Field(default="apartment", pattern="^(apartment|builder_floor|independent_house|villa|plot)$")
    property_segment: str = Field(default="residential", pattern="^(residential|commercial)$")


class DataTrustToolInput(BaseModel):
    city_name: Optional[str] = Field(default=None, max_length=80)


class ScenarioToolInput(BaseModel):
    city_name: Optional[str] = Field(default=None, max_length=80)
    locality_name: Optional[str] = Field(default=None, max_length=100)
    interest_rate_delta_bps: float = Field(default=0.0, ge=-400.0, le=500.0)
    property_demand_change_pct: float = Field(default=0.0, ge=-40.0, le=40.0)
    housing_supply_change_pct: float = Field(default=0.0, ge=-40.0, le=40.0)
    rental_demand_change_pct: float = Field(default=0.0, ge=-40.0, le=40.0)
    infra_delay_months: int = Field(default=0, ge=-24, le=60)
    operating_cost_change_pct: float = Field(default=0.0, ge=-30.0, le=60.0)
    horizon_months: int = Field(default=12)


# ---------------------------------------------------------------------------
# Phase A3: Operational Intelligence Schemas & Read-Only Tool Inputs
# ---------------------------------------------------------------------------


class OperationalEvidenceItem(BaseModel):
    evidence_id: str
    source_service: str
    record_id: Optional[str] = None
    observation_timestamp: Optional[str] = None
    data_classification: str
    location: Optional[str] = None
    evidence_status: str
    summary: str


class OperationalFinding(BaseModel):
    finding_id: str
    category: str = Field(..., pattern="^(fact|condition|warning|insufficient_evidence|unavailable)$")
    statement: str
    evidence_id: str
    data_classification: str


class OperationalRecommendation(BaseModel):
    action: str
    priority: str = Field(default="medium", pattern="^(high|medium|low)$")
    requires_human_approval: bool = True
    reason: str = ""


class OperationalIntelligenceResponse(BaseModel):
    investigation_type: str
    summary: str
    severity: str = Field(..., pattern="^(info|warning|critical)$")
    findings: List[OperationalFinding] = Field(default_factory=list)
    evidence: List[OperationalEvidenceItem] = Field(default_factory=list)
    interpretation: str
    confidence: str = Field(..., pattern="^(high|moderate|low|insufficient)$")
    limitations: List[str] = Field(default_factory=list)
    recommended_actions: List[OperationalRecommendation] = Field(default_factory=list)
    requires_human_review: bool = True
    read_only_enforced: bool = True
    historical_vs_current_note: str
    tools_executed: List[ToolCallTrace] = Field(default_factory=list)
    synthesis_mode: str
    llm_status: str
    session_id: str
    conversation_turn: int = 1
    generated_at: str


class OpsJobHistoryInput(BaseModel):
    job_key: Optional[str] = Field(default=None, max_length=80)
    status: Optional[str] = Field(default=None, pattern="^(PENDING|RUNNING|SUCCESS|SKIPPED|FAILED)$")
    hours: int = Field(default=72, ge=1, le=720)
    limit: int = Field(default=15, ge=1, le=25)


class OpsExecutionDetailInput(BaseModel):
    execution_id: int = Field(..., ge=1)


class OpsEventStatusInput(BaseModel):
    event_type: Optional[str] = Field(default=None, max_length=64)
    processing_status: Optional[str] = Field(default=None, pattern="^(PENDING|PROCESSING|PROCESSED|FAILED)$")
    hours: int = Field(default=72, ge=1, le=720)
    limit: int = Field(default=15, ge=1, le=25)


class OpsEventDetailInput(BaseModel):
    event_id: int = Field(..., ge=1)


class OpsWorkflowRunInput(BaseModel):
    workflow_key: Optional[str] = Field(default=None, max_length=80)
    run_id: Optional[int] = Field(default=None, ge=1)
    limit: int = Field(default=10, ge=1, le=20)


class OpsDriftInput(BaseModel):
    city_name: Optional[str] = Field(default=None, max_length=80)
    property_segment: Optional[str] = Field(default=None, pattern="^(residential|commercial)$")


class OpsPeriodComparisonInput(BaseModel):
    hours: int = Field(default=24, ge=1, le=720)

