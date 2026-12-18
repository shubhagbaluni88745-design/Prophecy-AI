from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class State(Base):
    __tablename__ = "states"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    code: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    region: Mapped[str] = mapped_column(String(64), nullable=False)
    is_union_territory: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    lgd_code: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    census_2011_code: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    capital: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    census_2011_population: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    source_attribution: Mapped[str] = mapped_column(String(240), default="LGD / Census of India 2011", server_default="LGD / Census of India 2011")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    districts: Mapped[list["District"]] = relationship(back_populates="state", cascade="all, delete-orphan")
    cities: Mapped[list["City"]] = relationship(back_populates="state", cascade="all, delete-orphan")


class District(Base):
    __tablename__ = "districts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    state_id: Mapped[int] = mapped_column(ForeignKey("states.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    lgd_code: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    census_2011_code: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    headquarters: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    state: Mapped["State"] = relationship(back_populates="districts")
    cities: Mapped[list["City"]] = relationship(back_populates="district")

    __table_args__ = (UniqueConstraint("state_id", "name", name="uq_district_state_name"),)


class City(Base):
    __tablename__ = "cities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    state_id: Mapped[int] = mapped_column(ForeignKey("states.id", ondelete="CASCADE"), nullable=False, index=True)
    district_id: Mapped[Optional[int]] = mapped_column(ForeignKey("districts.id", ondelete="SET NULL"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    district_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    metropolitan_region: Mapped[Optional[str]] = mapped_column(String(140), nullable=True)
    alternative_names: Mapped[Optional[list[str]]] = mapped_column(JSON, default=list)
    lgd_code: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    urban_classification: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    census_population: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    census_population_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    nhb_residex_covered: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    rbi_hpi_covered: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    smart_city: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    region: Mapped[str] = mapped_column(String(64), default="North", server_default="North", index=True)
    city_group: Mapped[str] = mapped_column(String(32), default="group_c_tier2", server_default="group_c_tier2")
    tier: Mapped[str] = mapped_column(String(32), default="Tier-1")
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    data_availability_status: Mapped[str] = mapped_column(String(48), default="data_collection_pending")
    data_coverage_score: Mapped[float] = mapped_column(Float, default=0.0)
    real_data_coverage_score: Mapped[float] = mapped_column(Float, default=0.0, server_default="0.0")
    forecast_available: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    last_data_update_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_verified_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    source_attribution: Mapped[str] = mapped_column(String(240), default="LGD / Census of India 2011 / MoHUA", server_default="LGD / Census of India 2011 / MoHUA")
    boundary_geojson: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    is_pilot: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    state: Mapped["State"] = relationship(back_populates="cities")
    district: Mapped[Optional["District"]] = relationship(back_populates="cities")
    localities: Mapped[list["Locality"]] = relationship(back_populates="city", cascade="all, delete-orphan")

    __table_args__ = (UniqueConstraint("state_id", "name", name="uq_city_state_name"),)


class Locality(Base):
    __tablename__ = "localities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    city_id: Mapped[int] = mapped_column(ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    pin_code: Mapped[Optional[str]] = mapped_column(String(12), nullable=True, index=True)
    zone: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    urban_area_name: Mapped[Optional[str]] = mapped_column(String(140), nullable=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    geom_wkt: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    boundary_geojson: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    data_availability_status: Mapped[str] = mapped_column(String(48), default="demonstration_data_only")
    data_coverage_score: Mapped[float] = mapped_column(Float, default=0.0)
    median_price_sqft_inr: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    source_attribution: Mapped[Optional[str]] = mapped_column(String(240), nullable=True)
    last_data_update_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    city: Mapped["City"] = relationship(back_populates="localities")

    __table_args__ = (UniqueConstraint("city_id", "name", name="uq_locality_city_name"),)


class Property(Base):
    __tablename__ = "properties"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    locality_id: Mapped[int] = mapped_column(ForeignKey("localities.id", ondelete="CASCADE"), nullable=False, index=True)
    property_type: Mapped[str] = mapped_column(String(64), nullable=False)
    built_up_area_sqft: Mapped[float] = mapped_column(Float, nullable=False)
    carpet_area_sqft: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    bedrooms: Mapped[int] = mapped_column(Integer, nullable=False)
    bathrooms: Mapped[int] = mapped_column(Integer, nullable=False)
    property_age_years: Mapped[float] = mapped_column(Float, default=0.0)
    floor_number: Mapped[int] = mapped_column(Integer, default=1)
    total_floors: Mapped[int] = mapped_column(Integer, default=4)
    amenities_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    parking_available: Mapped[bool] = mapped_column(Boolean, default=True)
    condition: Mapped[str] = mapped_column(String(32), default="good")
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DataSource(Base):
    __tablename__ = "data_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    base_url: Mapped[str] = mapped_column(String(500), nullable=False)
    connector_type: Mapped[str] = mapped_column(String(64), nullable=False)
    connection_status: Mapped[str] = mapped_column(String(48), default="unverified")
    verification_status: Mapped[str] = mapped_column(String(48), default="unverified", server_default="unverified")
    expected_cadence_hours: Mapped[int] = mapped_column(Integer, default=24, server_default="24")
    source_attribution: Mapped[str] = mapped_column(Text, default="", server_default="")
    publisher_organization: Mapped[str] = mapped_column(String(180), default="", server_default="")
    source_classification: Mapped[str] = mapped_column(String(48), default="unknown", server_default="unknown")
    license_status: Mapped[str] = mapped_column(String(32), default="unverified", server_default="unverified")
    permitted_use_notes: Mapped[str] = mapped_column(Text, default="", server_default="")
    auth_required: Mapped[bool] = mapped_column(Boolean, default=False)
    is_configured: Mapped[bool] = mapped_column(Boolean, default=False)
    robots_respected: Mapped[bool] = mapped_column(Boolean, default=True)
    license_notes: Mapped[str] = mapped_column(Text, default="")
    last_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class IngestionRun(Base):
    __tablename__ = "ingestion_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    records_fetched: Mapped[int] = mapped_column(Integer, default=0)
    records_accepted: Mapped[int] = mapped_column(Integer, default=0)
    records_quarantined: Mapped[int] = mapped_column(Integer, default=0)
    records_deduplicated: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)


class DataQualityResult(Base):
    __tablename__ = "data_quality_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    ingestion_run_id: Mapped[Optional[int]] = mapped_column(ForeignKey("ingestion_runs.id", ondelete="SET NULL"), nullable=True, index=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    record_ref: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    check_name: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)  # passed | quarantined | warning
    severity: Mapped[str] = mapped_column(String(32), default="medium")
    details: Mapped[str] = mapped_column(Text, nullable=False)
    raw_payload_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PropertyListing(Base):
    __tablename__ = "property_listings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    locality_id: Mapped[int] = mapped_column(ForeignKey("localities.id", ondelete="CASCADE"), nullable=False, index=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    source_record_id: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    record_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    property_segment: Mapped[str] = mapped_column(String(32), default="residential", server_default="residential", index=True)
    property_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    asking_price_inr: Mapped[float] = mapped_column(Float, nullable=False)
    built_up_area_sqft: Mapped[float] = mapped_column(Float, nullable=False)
    carpet_area_sqft: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    price_per_sqft_inr: Mapped[float] = mapped_column(Float, nullable=False)
    bedrooms: Mapped[int] = mapped_column(Integer, nullable=False)
    bathrooms: Mapped[int] = mapped_column(Integer, nullable=False)
    property_age_years: Mapped[float] = mapped_column(Float, default=0.0)
    floor_number: Mapped[int] = mapped_column(Integer, default=1)
    total_floors: Mapped[int] = mapped_column(Integer, default=4)
    parking_available: Mapped[bool] = mapped_column(Boolean, default=True)
    amenities_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    condition: Mapped[str] = mapped_column(String(32), default="good")
    event_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    publication_timestamp: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    collection_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    validation_status: Mapped[str] = mapped_column(String(32), default="validated")
    quality_score: Mapped[float] = mapped_column(Float, default=1.0)
    is_duplicate: Mapped[bool] = mapped_column(Boolean, default=False)
    is_stale: Mapped[bool] = mapped_column(Boolean, default=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    data_origin: Mapped[str] = mapped_column(String(48), default="synthetic_demo")
    currency: Mapped[str] = mapped_column(String(8), default="INR", server_default="INR")
    measurement_unit: Mapped[str] = mapped_column(String(16), default="sqft", server_default="sqft")
    source_reference: Mapped[str] = mapped_column(String(240), default="", server_default="")
    license_classification: Mapped[str] = mapped_column(String(48), default="synthetic_demo", server_default="synthetic_demo")
    verification_status: Mapped[str] = mapped_column(String(32), default="synthetic_baseline", server_default="synthetic_baseline")
    raw_payload_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)

    __table_args__ = (Index("ix_listing_loc_type_time", "locality_id", "property_type", "event_timestamp"),)


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    locality_id: Mapped[int] = mapped_column(ForeignKey("localities.id", ondelete="CASCADE"), nullable=False, index=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    source_record_id: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    record_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    property_segment: Mapped[str] = mapped_column(String(32), default="residential", server_default="residential", index=True)
    property_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    registered_price_inr: Mapped[float] = mapped_column(Float, nullable=False)
    built_up_area_sqft: Mapped[float] = mapped_column(Float, nullable=False)
    carpet_area_sqft: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    price_per_sqft_inr: Mapped[float] = mapped_column(Float, nullable=False)
    registration_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    publication_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    collection_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    validation_status: Mapped[str] = mapped_column(String(32), default="validated")
    quality_score: Mapped[float] = mapped_column(Float, default=1.0)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    data_origin: Mapped[str] = mapped_column(String(48), default="synthetic_demo")
    currency: Mapped[str] = mapped_column(String(8), default="INR", server_default="INR")
    measurement_unit: Mapped[str] = mapped_column(String(16), default="sqft", server_default="sqft")
    source_reference: Mapped[str] = mapped_column(String(240), default="", server_default="")
    license_classification: Mapped[str] = mapped_column(String(48), default="synthetic_demo", server_default="synthetic_demo")
    verification_status: Mapped[str] = mapped_column(String(32), default="synthetic_baseline", server_default="synthetic_baseline")
    raw_payload_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)


class MarketObservation(Base):
    __tablename__ = "market_observations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    locality_id: Mapped[int] = mapped_column(ForeignKey("localities.id", ondelete="CASCADE"), nullable=False, index=True)
    city_id: Mapped[int] = mapped_column(ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    property_segment: Mapped[str] = mapped_column(String(32), default="residential", server_default="residential", index=True)
    property_category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    observation_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)  # asking_price | registered_transaction
    period_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    publication_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    median_price_sqft_inr: Mapped[float] = mapped_column(Float, nullable=False)
    p25_price_sqft_inr: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    p75_price_sqft_inr: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    listing_count: Mapped[int] = mapped_column(Integer, default=0)
    transaction_count: Mapped[int] = mapped_column(Integer, default=0)
    yoy_change_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    qoq_change_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    collection_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    validation_status: Mapped[str] = mapped_column(String(32), default="validated")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    data_origin: Mapped[str] = mapped_column(String(48), default="synthetic_demo")
    currency: Mapped[str] = mapped_column(String(8), default="INR", server_default="INR")
    measurement_unit: Mapped[str] = mapped_column(String(16), default="sqft", server_default="sqft")
    source_reference: Mapped[str] = mapped_column(String(240), default="", server_default="")
    license_classification: Mapped[str] = mapped_column(String(48), default="synthetic_demo", server_default="synthetic_demo")
    verification_status: Mapped[str] = mapped_column(String(32), default="synthetic_baseline", server_default="synthetic_baseline")

    __table_args__ = (
        Index("ix_obs_loc_cat_type_period", "locality_id", "property_category", "observation_type", "period_date"),
    )


class RentalObservation(Base):
    __tablename__ = "rental_observations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    locality_id: Mapped[Optional[int]] = mapped_column(ForeignKey("localities.id", ondelete="SET NULL"), nullable=True, index=True)
    city_id: Mapped[int] = mapped_column(ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    property_segment: Mapped[str] = mapped_column(String(32), default="residential", server_default="residential", index=True)
    property_category: Mapped[str] = mapped_column(String(64), default="apartment", server_default="apartment", index=True)
    observation_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)  # rental_asking | rental_registered
    period_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    publication_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    monthly_rent_inr: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    rent_per_sqft_inr: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(8), default="INR", server_default="INR")
    measurement_unit: Mapped[str] = mapped_column(String(16), default="sqft", server_default="sqft")
    sample_count: Mapped[int] = mapped_column(Integer, default=0)
    collection_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    validation_status: Mapped[str] = mapped_column(String(32), default="validated")
    verification_status: Mapped[str] = mapped_column(String(32), default="verified_official", server_default="verified_official")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    data_origin: Mapped[str] = mapped_column(String(48), default="licensed_partner_feed")
    source_reference: Mapped[str] = mapped_column(String(240), default="", server_default="")
    license_classification: Mapped[str] = mapped_column(String(48), default="commercial_licensed", server_default="commercial_licensed")
    raw_payload_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)

    __table_args__ = (
        Index("ix_rental_city_loc_type_period", "city_id", "locality_id", "observation_type", "period_date"),
    )


class QuarantinedRecord(Base):
    __tablename__ = "quarantined_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    ingestion_run_id: Mapped[Optional[int]] = mapped_column(ForeignKey("ingestion_runs.id", ondelete="SET NULL"), nullable=True, index=True)
    dataset_id: Mapped[Optional[int]] = mapped_column(ForeignKey("official_datasets.id", ondelete="SET NULL"), nullable=True, index=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_record_id: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    city_id: Mapped[Optional[int]] = mapped_column(ForeignKey("cities.id", ondelete="SET NULL"), nullable=True, index=True)
    locality_id: Mapped[Optional[int]] = mapped_column(ForeignKey("localities.id", ondelete="SET NULL"), nullable=True, index=True)
    rejection_reason: Mapped[str] = mapped_column(String(180), nullable=False)
    resolution_status: Mapped[str] = mapped_column(String(32), default="open", server_default="open")
    validation_issues_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    raw_payload_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    quarantined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class MarketIndex(Base):
    __tablename__ = "market_indices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    city_id: Mapped[Optional[int]] = mapped_column(ForeignKey("cities.id", ondelete="SET NULL"), nullable=True, index=True)
    index_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    index_series: Mapped[str] = mapped_column(String(120), nullable=False)
    index_category: Mapped[str] = mapped_column(String(48), default="official_residential_index", server_default="official_residential_index", index=True)
    property_category: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    period_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    publication_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    index_value: Mapped[float] = mapped_column(Float, nullable=False)
    base_period: Mapped[str] = mapped_column(String(48), default="FY 2017-18 = 100")
    measurement_unit: Mapped[str] = mapped_column(String(32), default="index_points", server_default="index_points")
    currency: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    yoy_change_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    collection_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    validation_status: Mapped[str] = mapped_column(String(32), default="validated")
    verification_status: Mapped[str] = mapped_column(String(32), default="verified_official", server_default="verified_official")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    data_origin: Mapped[str] = mapped_column(String(48), default="synthetic_demo")
    source_reference: Mapped[str] = mapped_column(String(240), default="", server_default="")
    license_classification: Mapped[str] = mapped_column(String(48), default="public_authority_attribution", server_default="public_authority_attribution")
    raw_payload_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)


class InfrastructureProject(Base):
    __tablename__ = "infrastructure_projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    city_id: Mapped[int] = mapped_column(ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True)
    locality_id: Mapped[Optional[int]] = mapped_column(ForeignKey("localities.id", ondelete="SET NULL"), nullable=True, index=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(220), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(64), nullable=False)
    corridor_or_line: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    expected_completion_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    estimated_budget_cr: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    impact_radius_km: Mapped[float] = mapped_column(Float, default=3.0)
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    source_url: Mapped[str] = mapped_column(String(500), default="")
    verification_status: Mapped[str] = mapped_column(String(48), default="unverified")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    data_origin: Mapped[str] = mapped_column(String(48), default="curated_public_reference")
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EconomicIndicator(Base):
    __tablename__ = "economic_indicators"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    indicator_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    indicator_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    geography: Mapped[str] = mapped_column(String(64), default="India")
    period_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    publication_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    collection_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    validation_status: Mapped[str] = mapped_column(String(32), default="validated", server_default="validated")
    verification_status: Mapped[str] = mapped_column(String(32), default="verified_official", server_default="verified_official")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    data_origin: Mapped[str] = mapped_column(String(48), default="synthetic_demo")
    source_reference: Mapped[str] = mapped_column(String(240), default="", server_default="")
    license_classification: Mapped[str] = mapped_column(String(48), default="public_authority_attribution", server_default="public_authority_attribution")


class NewsArticle(Base):
    __tablename__ = "news_articles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    source_id: Mapped[Optional[int]] = mapped_column(ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True, index=True)
    headline: Mapped[str] = mapped_column(String(400), nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="")
    original_source: Mapped[str] = mapped_column(String(160), nullable=False)
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    location: Mapped[str] = mapped_column(String(120), default="India")
    city_id: Mapped[Optional[int]] = mapped_column(ForeignKey("cities.id", ondelete="SET NULL"), nullable=True, index=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    source_url: Mapped[str] = mapped_column(String(600), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(48), default="unverified")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    data_origin: Mapped[str] = mapped_column(String(48), default="rss_feed")
    content_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)


class Anomaly(Base):
    __tablename__ = "anomalies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    locality_id: Mapped[Optional[int]] = mapped_column(ForeignKey("localities.id", ondelete="SET NULL"), nullable=True, index=True)
    city_id: Mapped[Optional[int]] = mapped_column(ForeignKey("cities.id", ondelete="SET NULL"), nullable=True, index=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    anomaly_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    anomaly_category: Mapped[str] = mapped_column(String(32), nullable=False)  # market_shift | data_quality
    severity: Mapped[str] = mapped_column(String(24), default="medium")
    detector_name: Mapped[str] = mapped_column(String(64), nullable=False)
    anomaly_score: Mapped[float] = mapped_column(Float, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(32), default="open")
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class ModelRegistry(Base):
    __tablename__ = "model_registry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    model_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    engine_type: Mapped[str] = mapped_column(String(48), nullable=False)  # valuation | forecasting | anomaly
    algorithm: Mapped[str] = mapped_column(String(80), nullable=False)
    version: Mapped[str] = mapped_column(String(48), nullable=False)
    artifact_path: Mapped[str] = mapped_column(String(400), nullable=False)
    mlflow_run_id: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="candidate")  # candidate | validated | production | archived
    training_data_origin: Mapped[str] = mapped_column(String(64), default="synthetic_demo")
    training_rows: Mapped[int] = mapped_column(Integer, default=0)
    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    feature_schema_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    limitations: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    evaluations: Mapped[list["ModelEvaluation"]] = relationship(back_populates="model", cascade="all, delete-orphan")


class ModelEvaluation(Base):
    __tablename__ = "model_evaluations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    model_id: Mapped[int] = mapped_column(ForeignKey("model_registry.id", ondelete="CASCADE"), nullable=False, index=True)
    geography_scope: Mapped[str] = mapped_column(String(120), default="Delhi NCR")
    horizon_months: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    mae: Mapped[float] = mapped_column(Float, nullable=False)
    rmse: Mapped[float] = mapped_column(Float, nullable=False)
    mape: Mapped[float] = mapped_column(Float, nullable=False)
    wape: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    r2_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    directional_accuracy: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    interval_coverage: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    data_drift_psi: Mapped[float] = mapped_column(Float, default=0.0)
    model_drift_status: Mapped[str] = mapped_column(String(32), default="stable")
    validation_passed: Mapped[bool] = mapped_column(Boolean, default=False)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    metrics_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)

    model: Mapped["ModelRegistry"] = relationship(back_populates="evaluations")


class Prediction(Base):
    __tablename__ = "predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    model_id: Mapped[int] = mapped_column(ForeignKey("model_registry.id", ondelete="CASCADE"), nullable=False, index=True)
    prediction_type: Mapped[str] = mapped_column(String(32), nullable=False)  # valuation | forecast
    city_id: Mapped[Optional[int]] = mapped_column(ForeignKey("cities.id", ondelete="SET NULL"), nullable=True, index=True)
    locality_id: Mapped[Optional[int]] = mapped_column(ForeignKey("localities.id", ondelete="SET NULL"), nullable=True, index=True)
    property_category: Mapped[str] = mapped_column(String(64), default="apartment")
    target_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    horizon_months: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    predicted_value: Mapped[float] = mapped_column(Float, nullable=False)
    lower_bound: Mapped[float] = mapped_column(Float, nullable=False)
    upper_bound: Mapped[float] = mapped_column(Float, nullable=False)
    confidence_level: Mapped[float] = mapped_column(Float, default=0.80)
    data_sufficiency_status: Mapped[str] = mapped_column(String(32), default="sufficient")
    limitations: Mapped[str] = mapped_column(Text, default="")
    explanation_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PredictionEvaluation(Base):
    __tablename__ = "prediction_evaluations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    prediction_id: Mapped[int] = mapped_column(ForeignKey("predictions.id", ondelete="CASCADE"), nullable=False, index=True)
    actual_value: Mapped[float] = mapped_column(Float, nullable=False)
    absolute_error: Mapped[float] = mapped_column(Float, nullable=False)
    percentage_error: Mapped[float] = mapped_column(Float, nullable=False)
    within_interval: Mapped[bool] = mapped_column(Boolean, nullable=False)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="analyst")  # viewer | analyst | admin
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    city_id: Mapped[Optional[int]] = mapped_column(ForeignKey("cities.id", ondelete="SET NULL"), nullable=True, index=True)
    locality_id: Mapped[Optional[int]] = mapped_column(ForeignKey("localities.id", ondelete="SET NULL"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    alert_type: Mapped[str] = mapped_column(String(64), nullable=False)
    condition_metric: Mapped[str] = mapped_column(String(64), nullable=False)
    condition_operator: Mapped[str] = mapped_column(String(16), nullable=False)
    threshold_value: Mapped[float] = mapped_column(Float, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    alert_id: Mapped[Optional[int]] = mapped_column(ForeignKey("alerts.id", ondelete="SET NULL"), nullable=True, index=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    category: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    source_event_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("automation_events.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    related_execution_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("automation_executions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    city_id: Mapped[Optional[int]] = mapped_column(ForeignKey("cities.id", ondelete="SET NULL"), nullable=True, index=True)
    locality_id: Mapped[Optional[int]] = mapped_column(ForeignKey("localities.id", ondelete="SET NULL"), nullable=True, index=True)
    dedup_key: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(220), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(24), default="info")
    metadata_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledged_by_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    delivery_channel: Mapped[str] = mapped_column(String(32), default="in_app", server_default="in_app")
    email_delivery_status: Mapped[str] = mapped_column(
        String(32),
        default="disabled_not_configured",
        server_default="disabled_not_configured",
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AgentConversation(Base):
    __tablename__ = "agent_conversations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    session_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    user_query: Mapped[str] = mapped_column(Text, nullable=False)
    intent: Mapped[str] = mapped_column(String(64), nullable=False)
    tools_called_json: Mapped[list[Dict[str, Any]]] = mapped_column(JSON, default=list)
    structured_response_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    citations_json: Mapped[list[Dict[str, Any]]] = mapped_column(JSON, default=list)
    data_freshness_note: Mapped[str] = mapped_column(String(300), default="")
    limitations_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    resource: Mapped[str] = mapped_column(String(160), nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, default=200)
    ip_address: Mapped[str] = mapped_column(String(64), default="unknown")
    details: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class MarketScenario(Base):
    __tablename__ = "market_scenarios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    city_id: Mapped[int] = mapped_column(ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True)
    locality_id: Mapped[Optional[int]] = mapped_column(ForeignKey("localities.id", ondelete="SET NULL"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    assumptions_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    latest_result_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class UserPreference(Base):
    __tablename__ = "user_preferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    default_city_id: Mapped[Optional[int]] = mapped_column(ForeignKey("cities.id", ondelete="SET NULL"), nullable=True)
    default_locality_id: Mapped[Optional[int]] = mapped_column(ForeignKey("localities.id", ondelete="SET NULL"), nullable=True)
    preferred_property_category: Mapped[str] = mapped_column(String(48), default="apartment")
    preferred_property_segment: Mapped[str] = mapped_column(String(32), default="residential")
    preferred_theme: Mapped[str] = mapped_column(String(24), default="navy")  # navy | slate
    compact_density: Mapped[bool] = mapped_column(Boolean, default=False)
    notify_price_alerts: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_drift_alerts: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_system_failures: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    notify_data_quality: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    notify_automation_events: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    minimum_notification_severity: Mapped[str] = mapped_column(String(24), default="info", server_default="info")
    in_app_notifications_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    email_notifications_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    dashboard_widgets_json: Mapped[Dict[str, Any]] = mapped_column(
        JSON,
        default=lambda: {"watchlist": True, "alerts": True, "reports": True, "scenarios": True, "model_health": True},
    )
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class WatchlistLocality(Base):
    __tablename__ = "watchlist_localities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    city_id: Mapped[int] = mapped_column(ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True)
    locality_id: Mapped[int] = mapped_column(ForeignKey("localities.id", ondelete="CASCADE"), nullable=False, index=True)
    notes: Mapped[str] = mapped_column(String(240), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SavedSearch(Base):
    __tablename__ = "saved_searches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    target_module: Mapped[str] = mapped_column(String(48), default="explorer")
    city_id: Mapped[Optional[int]] = mapped_column(ForeignKey("cities.id", ondelete="SET NULL"), nullable=True)
    locality_id: Mapped[Optional[int]] = mapped_column(ForeignKey("localities.id", ondelete="SET NULL"), nullable=True)
    property_category: Mapped[str] = mapped_column(String(48), default="apartment")
    property_segment: Mapped[str] = mapped_column(String(32), default="residential")
    filters_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class GeneratedReportRecord(Base):
    __tablename__ = "generated_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    report_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    report_type: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    city_id: Mapped[Optional[int]] = mapped_column(ForeignKey("cities.id", ondelete="SET NULL"), nullable=True)
    locality_id: Mapped[Optional[int]] = mapped_column(ForeignKey("localities.id", ondelete="SET NULL"), nullable=True)
    request_params_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    payload_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)



class AutomationJob(Base):
    __tablename__ = "automation_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    job_key: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    job_name: Mapped[str] = mapped_column(String(160), nullable=False)
    job_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1", index=True)
    schedule_type: Mapped[str] = mapped_column(String(24), default="interval", server_default="interval")
    schedule_config_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    max_retries: Mapped[int] = mapped_column(Integer, default=2, server_default="2")
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=120, server_default="120")
    last_execution_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    last_execution_status: Mapped[Optional[str]] = mapped_column(String(24), nullable=True, index=True)
    last_execution_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    next_execution_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    executions: Mapped[List["AutomationExecution"]] = relationship(
        back_populates="job",
        cascade="all, delete-orphan",
    )


class AutomationExecution(Base):
    __tablename__ = "automation_executions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    job_id: Mapped[int] = mapped_column(
        ForeignKey("automation_jobs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    triggered_by_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    execution_status: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    trigger_type: Mapped[str] = mapped_column(String(24), nullable=False, default="scheduled")
    correlation_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    parent_workflow_run_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("automation_workflow_runs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    trigger_event_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("automation_events.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    attempt_number: Mapped[int] = mapped_column(Integer, default=1)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    execution_summary_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    job: Mapped["AutomationJob"] = relationship(back_populates="executions")

    __table_args__ = (
        Index("ix_automation_exec_job_started", "job_id", "started_at"),
    )


class AutomationEvent(Base):
    __tablename__ = "automation_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    event_uid: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    event_source: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    payload_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    processing_status: Mapped[str] = mapped_column(String(24), default="PENDING", server_default="PENDING", index=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    max_retries: Mapped[int] = mapped_column(Integer, default=3, server_default="3")
    next_retry_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    processed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    processing_duration_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    error_details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    result_summary_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    source_execution_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("automation_executions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    __table_args__ = (
        Index("ix_automation_events_status_retry", "processing_status", "next_retry_at"),
    )


class AutomationEventRule(Base):
    __tablename__ = "automation_event_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    rule_key: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(24), default="warning", server_default="warning")
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1", index=True)
    cooldown_minutes: Mapped[int] = mapped_column(Integer, default=60, server_default="60")
    dedup_window_minutes: Mapped[int] = mapped_column(Integer, default=120, server_default="120")
    action_type: Mapped[str] = mapped_column(String(32), default="notify", server_default="notify")
    target_workflow_key: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    notification_category: Mapped[str] = mapped_column(String(64), nullable=False)
    threshold_note: Mapped[str] = mapped_column(Text, default="", server_default="")
    last_triggered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class AutomationWorkflow(Base):
    __tablename__ = "automation_workflows"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    workflow_key: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1", index=True)
    steps_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    last_run_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    last_run_status: Mapped[Optional[str]] = mapped_column(String(24), nullable=True, index=True)
    last_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    runs: Mapped[List["AutomationWorkflowRun"]] = relationship(
        back_populates="workflow",
        cascade="all, delete-orphan",
    )


class AutomationWorkflowRun(Base):
    __tablename__ = "automation_workflow_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    workflow_id: Mapped[int] = mapped_column(
        ForeignKey("automation_workflows.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    triggered_by_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    trigger_type: Mapped[str] = mapped_column(String(24), default="manual", server_default="manual")
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    trigger_event_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("automation_events.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(24), default="RUNNING", server_default="RUNNING", index=True)
    step_results_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    summary_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    workflow: Mapped["AutomationWorkflow"] = relationship(back_populates="runs")


class OfficialDataset(Base):
    """Dataset-level registry under DataSource enforcing licence gating, provenance & checksum tracking."""
    __tablename__ = "official_datasets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    dataset_key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(220), nullable=False)
    publisher: Mapped[str] = mapped_column(String(180), nullable=False)
    source_classification: Mapped[str] = mapped_column(String(48), default="unknown", server_default="unknown", index=True)
    dataset_url: Mapped[str] = mapped_column(String(500), nullable=False)
    resource_identifier: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    data_category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    geographic_resolution: Mapped[str] = mapped_column(String(32), default="national", server_default="national")
    temporal_coverage: Mapped[str] = mapped_column(String(120), default="", server_default="")
    update_frequency: Mapped[str] = mapped_column(String(48), default="quarterly", server_default="quarterly")
    access_method: Mapped[str] = mapped_column(String(48), default="portal_interactive_export", server_default="portal_interactive_export")
    available_formats_json: Mapped[List[str]] = mapped_column(JSON, default=list)
    license_name: Mapped[str] = mapped_column(String(160), default="Unverified", server_default="Unverified")
    license_status: Mapped[str] = mapped_column(String(32), default="unverified", server_default="unverified", index=True)
    permitted_use: Mapped[str] = mapped_column(Text, default="", server_default="")
    attribution_text: Mapped[str] = mapped_column(String(300), default="", server_default="")
    approved_for_ingestion: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", index=True)
    authorization_review_status: Mapped[str] = mapped_column(String(32), default="unreviewed", server_default="unreviewed", index=True)
    approved_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_by_email: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    allow_storage: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    allow_commercial_use: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    license_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    licensing_evidence_summary: Mapped[str] = mapped_column(Text, default="", server_default="")
    acquisition_status: Mapped[str] = mapped_column(String(40), default="discovered", server_default="discovered", index=True)
    publication_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    last_retrieved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    sha256_checksum: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    local_file_path: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    file_size_bytes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    record_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    covered_geo_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    known_limitations: Mapped[str] = mapped_column(Text, default="", server_default="")
    metadata_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    attempts: Mapped[List["AcquisitionAttempt"]] = relationship(
        back_populates="dataset",
        cascade="all, delete-orphan",
    )
    authorization_reviews: Mapped[List["DatasetAuthorizationReview"]] = relationship(
        back_populates="dataset",
        cascade="all, delete-orphan",
    )


class DatasetAuthorizationReview(Base):
    """Immutable audit log of explicit administrator authorization/rejection/revocation decisions."""
    __tablename__ = "dataset_authorization_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("official_datasets.id", ondelete="CASCADE"), nullable=False, index=True)
    reviewer_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    reviewer_email: Mapped[str] = mapped_column(String(180), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # approve | reject | revoke | baseline_seed
    approved_allow_storage: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    approved_allow_commercial_use: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    license_status_at_review: Mapped[str] = mapped_column(String(32), nullable=False)
    license_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    evidence_reference: Mapped[str] = mapped_column(String(400), nullable=False)
    review_notes: Mapped[str] = mapped_column(Text, nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    dataset: Mapped["OfficialDataset"] = relationship(back_populates="authorization_reviews")


class PreviewConfirmationToken(Base):
    """Durable, atomic single-use JTI registry for preview/confirm manual import tokens."""
    __tablename__ = "preview_confirmation_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    jti: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    token_version: Mapped[int] = mapped_column(Integer, default=2, server_default="2")
    source_slug: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    dataset_key: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    dataset_type: Mapped[str] = mapped_column(String(40), nullable=False, default="", server_default="")
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    issued_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    consumed_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="issued", server_default="issued", index=True)  # issued | consumed | failed
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    consumed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    ingestion_run_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    failure_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class AcquisitionAttempt(Base):
    """Audit trail for every lawful access, download, checksum verification, or blocked probe."""
    __tablename__ = "acquisition_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("official_datasets.id", ondelete="CASCADE"), nullable=False, index=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    attempted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    attempt_mode: Mapped[str] = mapped_column(String(48), nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    http_status_code: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    target_url: Mapped[str] = mapped_column(String(500), default="", server_default="")
    local_file_path: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    sha256_checksum: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    is_duplicate_download: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    error_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    diagnostics_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)

    dataset: Mapped["OfficialDataset"] = relationship(back_populates="attempts")
