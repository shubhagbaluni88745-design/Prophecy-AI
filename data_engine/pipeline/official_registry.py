"""
Phase D2 — Centralized Official Source & Dataset Registry, Licence Gate,
Lawful Acquisition Tracker, Checksum Deduplication & Geographic Coverage Mapper.

Strictly enforces:
- Dataset metadata registration with real publisher, licence status,permitted use, and attribution.
- Licence verification gating (`approved_for_ingestion=True` and `license_status='verified'`).
- Honest acquisition status tracking (`discovered`, `metadata_verified`, `licence_verified`,
  `auth_required`, `access_restricted`, `unavailable`, `downloaded`, `checksum_verified`,
  `validation_passed`, `quarantined`, `approved_for_ingestion`).
- Zero fabrication of downloads, network responses, or source reliability.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import httpx
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app.core.config import BASE_DIR, get_settings
from backend.app.core.logging import redact_secrets
from backend.app.db.models import (
    AcquisitionAttempt,
    City,
    DatasetAuthorizationReview,
    DataSource,
    District,
    EconomicIndicator,
    InfrastructureProject,
    Locality,
    MarketIndex,
    MarketObservation,
    OfficialDataset,
    PropertyListing,
    QuarantinedRecord,
    RentalObservation,
    State,
    Transaction,
)
from data_engine.connectors.base import validate_external_url
from data_engine.connectors.bulk_parsers import file_sha256


ACQUISITION_STATUSES = (
    "discovered",
    "metadata_verified",
    "licence_verified",
    "auth_required",
    "access_restricted",
    "unavailable",
    "downloaded",
    "checksum_verified",
    "validation_passed",
    "quarantined",
    "approved_for_ingestion",
)

SOURCE_CLASSIFICATIONS = (
    "official_government",
    "official_regulator",
    "official_public_dataset",
    "curated_reference",
    "third_party",
    "synthetic_demo",
    "unknown",
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _rel_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(BASE_DIR.resolve()).as_posix()
    except Exception:
        return path.as_posix()


def _source_definitions() -> List[Dict[str, Any]]:
    return [
        {
            "slug": "rbi_dbie",
            "name": "Reserve Bank of India (DBIE) Statistical Releases",
            "category": "official_macro_index",
            "base_url": "https://data.rbi.org.in/DBIE/#/dbie/home",
            "connector_type": "official_portal_bulk",
            "publisher_organization": "Reserve Bank of India (RBI)",
            "source_classification": "official_regulator",
            "license_status": "verified",
            "source_attribution": "Reserve Bank of India — Quarterly House Price Index & Database on Indian Economy (DBIE)",
            "license_notes": "RBI Copyright Policy: personal, research & educational download permitted with proper attribution; no distortion.",
            "permitted_use_notes": "Analytical & research use permitted with explicit RBI attribution and disclaimers; automated SPA scraping unsupported.",
            "expected_cadence_hours": 2160,
            "auth_required": False,
        },
        {
            "slug": "nhb_residex",
            "name": "NHB RESIDEX Housing Price Index",
            "category": "official_housing_index",
            "base_url": "https://residex.nhbonline.org.in/",
            "connector_type": "official_portal_bulk",
            "publisher_organization": "National Housing Bank (NHB)",
            "source_classification": "official_government",
            "license_status": "restricted",
            "source_attribution": "National Housing Bank (NHB) — RESIDEX 50-City Housing Price Index",
            "license_notes": "NHB retains intellectual property rights; unauthorized reproduction or commercial exploitation prohibited without permission.",
            "permitted_use_notes": "Coverage registry metadata verified; numerical HPI workbook redistribution requires explicit NHB permission.",
            "expected_cadence_hours": 2160,
            "auth_required": False,
        },
        {
            "slug": "mospi",
            "name": "MoSPI eSankhyiki & CPI Housing",
            "category": "official_macro_index",
            "base_url": "https://api.mospi.gov.in",
            "connector_type": "official_rest_api",
            "publisher_organization": "Ministry of Statistics and Programme Implementation (MoSPI)",
            "source_classification": "official_government",
            "license_status": "verified",
            "source_attribution": "MoSPI Price Statistics Division — Consumer Price Index (Housing Subgroup)",
            "license_notes": "Governed by Revised Guidelines for Statistical Data Dissemination (GSDD) and NDSAP with MoSPI attribution.",
            "permitted_use_notes": "Permitted with attribution. Under 2012=100 base, Rural CPI Housing is not compiled (Urban & Combined only). API requires token.",
            "expected_cadence_hours": 720,
            "auth_required": True,
        },
        {
            "slug": "data_gov_in",
            "name": "data.gov.in Open Government Data Platform",
            "category": "open_gov_data",
            "base_url": "https://www.data.gov.in/",
            "connector_type": "official_rest_api",
            "publisher_organization": "National Informatics Centre (NIC) — OGD Platform India",
            "source_classification": "official_public_dataset",
            "license_status": "verified",
            "source_attribution": "Open Government Data (OGD) Platform India — data.gov.in",
            "license_notes": "Government Open Data License - India (GODL-India): royalty-free commercial & non-commercial reuse with mandatory attribution.",
            "permitted_use_notes": "Requires free registered DATA_GOV_IN_API_KEY and dataset Resource UUID; attribution link required.",
            "expected_cadence_hours": 720,
            "auth_required": True,
        },
        {
            "slug": "up_rera",
            "name": "State RERA Regulatory Portals (e.g., UP RERA)",
            "category": "regulatory_rera",
            "base_url": "https://www.up-rera.in/",
            "connector_type": "portal_adapter_only",
            "publisher_organization": "State Real Estate Regulatory Authorities (UP RERA / MahaRERA)",
            "source_classification": "official_regulator",
            "license_status": "restricted",
            "source_attribution": "State Real Estate Regulatory Authority (RERA) Public Project Disclosures",
            "license_notes": "Protected by interactive CAPTCHAs/session checks; no public unauthenticated bulk API.",
            "permitted_use_notes": "Must not bypass CAPTCHAs or anti-bot protections; manual inspection or authorized partner feed only.",
            "expected_cadence_hours": 720,
            "auth_required": True,
        },
        {
            "slug": "licensed_listings_api",
            "name": "Licensed Residential Listings & Rental Partner API",
            "category": "listings_feed",
            "base_url": "https://api.example-licensed-feed.invalid",
            "connector_type": "commercial_rest_api",
            "publisher_organization": "Commercial Real-Estate Data Provider (Unconfigured)",
            "source_classification": "third_party",
            "license_status": "unverified",
            "source_attribution": "Commercial Partner Feed (Requires Licence Agreement)",
            "license_notes": "Placeholder adapter for licensed asking listings and rental leases; commercial contract required.",
            "permitted_use_notes": "Strictly blocked from ingestion until active commercial licence & credentials are configured.",
            "expected_cadence_hours": 24,
            "auth_required": True,
        },
        {
            "slug": "india_real_estate_rss",
            "name": "Indian Real Estate & Urban Policy RSS Feeds",
            "category": "news_rss",
            "base_url": "https://economictimes.indiatimes.com/wealth/real-estate/rssfeeds/49983862.cms",
            "connector_type": "rss_syndicated",
            "publisher_organization": "Financial & Real Estate News Publishers",
            "source_classification": "third_party",
            "license_status": "unverified",
            "source_attribution": "Syndicated RSS Headlines & Source URLs",
            "license_notes": "Headline/metadata indexation only (`rss_syndicated`); publisher terms restrict full-text scraping.",
            "permitted_use_notes": "Contextual news monitoring only; never used to extract numeric transaction/listing prices.",
            "expected_cadence_hours": 24,
            "auth_required": False,
        },
        {
            "slug": "synthetic_demo_engine",
            "name": "PROPHECY Synthetic Demonstration Baseline",
            "category": "synthetic_demonstration",
            "base_url": "internal://synthetic-demo",
            "connector_type": "internal_synthetic",
            "publisher_organization": "PROPHECY AI Internal Engineering",
            "source_classification": "synthetic_demo",
            "license_status": "verified",
            "source_attribution": "Internal Synthetic NCR Baseline (Demo-Only)",
            "license_notes": "Internal software demonstration generator; explicitly isolated via is_synthetic=True.",
            "permitted_use_notes": "UI/ML test & NCR demo evaluation only; never represents verified real-world transactions.",
            "expected_cadence_hours": 168,
            "auth_required": False,
        },
    ]


def _dataset_definitions(db: Session) -> List[Dict[str, Any]]:
    settings = get_settings()
    state_cnt = db.query(func.count(State.id)).scalar() or 0
    district_cnt = db.query(func.count(District.id)).scalar() or 0
    city_cnt = db.query(func.count(City.id)).scalar() or 0
    rbi_cnt = (
        db.query(func.count(MarketIndex.id))
        .filter(MarketIndex.is_synthetic.is_(False), MarketIndex.index_series == "RBI_HPI_ALL_INDIA_2022_23")
        .scalar()
        or 0
    )
    census_cnt = (
        db.query(func.count(EconomicIndicator.id))
        .filter(EconomicIndicator.is_synthetic.is_(False), EconomicIndicator.data_origin == "census_of_india_2011")
        .scalar()
        or 0
    )
    mohua_cnt = (
        db.query(func.count(InfrastructureProject.id))
        .filter(InfrastructureProject.is_synthetic.is_(False), InfrastructureProject.data_origin == "official_mohua_public_reference")
        .scalar()
        or 0
    )
    nhb_flagged_cities = db.query(func.count(City.id)).filter(City.nhb_residex_covered.is_(True)).scalar() or 0

    nat_dir = BASE_DIR / "data" / "national"
    raw_dir = Path(settings.DATA_RAW_DIR)

    return [
        {
            "dataset_key": "lgd_states_uts_master",
            "source_slug": "data_gov_in",
            "title": "India 36 States & Union Territories Administrative Master (LGD)",
            "publisher": "Ministry of Panchayati Raj (MoPR)",
            "source_classification": "official_government",
            "dataset_url": "https://lgdirectory.gov.in/",
            "resource_identifier": "LGD-STATE-UT-MASTER",
            "data_category": "demographic_reference",
            "geographic_resolution": "state",
            "temporal_coverage": "Current statutory boundaries (36 States/UTs)",
            "update_frequency": "as_notified",
            "access_method": "local_curated_official",
            "available_formats": ["CSV", "JSON"],
            "license_name": "Government Open Data License - India (GODL-India)",
            "license_status": "verified",
            "permitted_use": "Public, analytical, and commercial reuse with Ministry of Panchayati Raj LGD attribution.",
            "attribution_text": "Source: Local Government Directory (LGD), Ministry of Panchayati Raj, Government of India",
            "approved_for_ingestion": True,
            "local_path": nat_dir / "states_and_uts.csv",
            "publication_date": date(2026, 12, 10),
            "record_count": int(state_cnt),
            "covered_geo_count": int(state_cnt),
            "known_limitations": "Authoritative administrative master for 28 States + 8 UTs; does not include sub-district/tehsil boundaries.",
        },
        {
            "dataset_key": "lgd_districts_urban_hubs",
            "source_slug": "data_gov_in",
            "title": "District Registry Mapping 89 Urban Centres",
            "publisher": "Ministry of Panchayati Raj (MoPR)",
            "source_classification": "official_government",
            "dataset_url": "https://lgdirectory.gov.in/",
            "resource_identifier": "LGD-DISTRICT-85-SUBSET",
            "data_category": "demographic_reference",
            "geographic_resolution": "district",
            "temporal_coverage": "2026 Urban Centre Hub Subset",
            "update_frequency": "as_notified",
            "access_method": "local_curated_official",
            "available_formats": ["CSV", "JSON"],
            "license_name": "Government Open Data License - India (GODL-India)",
            "license_status": "verified",
            "permitted_use": "Open reference with LGD attribution; preserves strict District -> State FK hierarchy.",
            "attribution_text": "Source: Local Government Directory (LGD), Ministry of Panchayati Raj",
            "approved_for_ingestion": True,
            "local_path": nat_dir / "districts.csv",
            "publication_date": date(2026, 12, 10),
            "record_count": int(district_cnt),
            "covered_geo_count": int(district_cnt),
            "known_limitations": "Covers 85 urban-hub districts supporting the 89 tracked cities, not all 780+ rural/non-tracked districts in India.",
        },
        {
            "dataset_key": "census_2011_state_populations",
            "source_slug": "rbi_dbie",
            "title": "Census of India 2011 State & UT Population Series",
            "publisher": "Office of the Registrar General & Census Commissioner, India",
            "source_classification": "official_government",
            "dataset_url": "https://censusindia.gov.in/",
            "resource_identifier": "CENSUS-2011-PCA-STATES",
            "data_category": "demographic_reference",
            "geographic_resolution": "state",
            "temporal_coverage": "2011-03-01 (Decennial Reference)",
            "update_frequency": "decennial",
            "access_method": "local_curated_official",
            "available_formats": ["CSV", "JSON"],
            "license_name": "Census of India Open Demographic Reference (NDSAP compatible)",
            "license_status": "verified",
            "permitted_use": "Analytical & research reuse with Census of India citation; never distributed down to cities.",
            "attribution_text": "Source: Office of the Registrar General & Census Commissioner, India (Census 2011)",
            "approved_for_ingestion": True,
            "local_path": nat_dir / "census_2011_state_populations.csv",
            "publication_date": date(2011, 3, 1),
            "record_count": int(census_cnt),
            "covered_geo_count": int(census_cnt),
            "known_limitations": "Only 32 pre-reorganization States/UTs; Andhra Pradesh (undivided), Telangana (2014), Jammu & Kashmir & Ladakh (2019) intentionally NULL.",
        },
        {
            "dataset_key": "mohua_metro_corridors_ref",
            "source_slug": "data_gov_in",
            "title": "MoHUA Metro Rail Corridors & Urban Transit Reference (Non-NCR)",
            "publisher": "Ministry of Housing and Urban Affairs (MoHUA)",
            "source_classification": "official_government",
            "dataset_url": "https://mohua.gov.in/",
            "resource_identifier": "MOHUA-METRO-CORRIDORS",
            "data_category": "infrastructure_reference",
            "geographic_resolution": "city",
            "temporal_coverage": "2026 Corridor Status Reference",
            "update_frequency": "semi_annual",
            "access_method": "local_curated_official",
            "available_formats": ["CSV", "JSON"],
            "license_name": "Government Open Data License - India (GODL-India)",
            "license_status": "verified",
            "permitted_use": "Public infrastructure status & proximity reference with MoHUA attribution; no causal price claims.",
            "attribution_text": "Source: Ministry of Housing and Urban Affairs (MoHUA) & respective Metro Rail SPVs",
            "approved_for_ingestion": True,
            "local_path": nat_dir / "official_mohua_metro_infrastructure.csv",
            "publication_date": date(2026, 12, 10),
            "record_count": int(mohua_cnt),
            "covered_geo_count": 17,
            "known_limitations": "17 non-NCR corridors verified; NCR corridor rows carry curated_public_reference requiring live check; no completion-date forecast.",
        },
        {
            "dataset_key": "rbi_hpi_all_india_quarterly",
            "source_slug": "rbi_dbie",
            "title": "RBI Quarterly All-India House Price Index (Base 2022-23 = 100)",
            "publisher": "Reserve Bank of India (RBI)",
            "source_classification": "official_regulator",
            "dataset_url": "https://www.rbi.org.in/",
            "resource_identifier": "RBI-PR-HPI-2022-23",
            "data_category": "official_price_index",
            "geographic_resolution": "national",
            "temporal_coverage": "Q2:2025-26 to Q2:2026-27 (4 imported quarters)",
            "update_frequency": "quarterly",
            "access_method": "local_curated_official",
            "available_formats": ["CSV", "JSON"],
            "license_name": "RBI Copyright Policy (Attribution Required)",
            "license_status": "verified",
            "permitted_use": "Research/analytical use with RBI attribution; aggregate All-India index points only (never unit INR/sqft).",
            "attribution_text": "Source: Reserve Bank of India (RBI) Quarterly HPI Press Releases (Base 2022-23 = 100)",
            "approved_for_ingestion": True,
            "local_path": nat_dir / "official_rbi_hpi_all_india.csv",
            "publication_date": date(2026, 11, 30),
            "record_count": int(rbi_cnt),
            "covered_geo_count": 1,
            "known_limitations": "National aggregate index only (city_id=NULL); 4 quarters imported locally; Q3:2025-26 & 18-city panel require DBIE file export.",
        },
        {
            "dataset_key": "rbi_dbie_hpi_18_cities",
            "source_slug": "rbi_dbie",
            "title": "RBI DBIE City-Wise House Price Index (18 Cities, Base 2022-23 = 100)",
            "publisher": "Reserve Bank of India (RBI)",
            "source_classification": "official_regulator",
            "dataset_url": "https://data.rbi.org.in/DBIE/#/dbie/home",
            "resource_identifier": "DBIE-REAL-SECTOR-HPI-18",
            "data_category": "official_price_index",
            "geographic_resolution": "city",
            "temporal_coverage": "Pending DBIE export download",
            "update_frequency": "quarterly",
            "access_method": "portal_interactive_export",
            "available_formats": ["XLSX", "CSV"],
            "license_name": "RBI Copyright Policy (Attribution Required)",
            "license_status": "verified",
            "permitted_use": "Analytical/research use with attribution; place exported DBIE CSV/XLSX in data/raw/rbi/ for validated ingestion.",
            "attribution_text": "Source: Reserve Bank of India — Database on Indian Economy (DBIE)",
            "approved_for_ingestion": True,
            "raw_dir": raw_dir / "rbi",
            "publication_date": date(2026, 11, 30),
            "covered_geo_count": 0,
            "known_limitations": "DBIE portal is a JS SPA (`#/dbie/home`) without unauthenticated bulk REST endpoint; outbound HTTP blocked in sandbox.",
        },
        {
            "dataset_key": "nhb_residex_50_cities",
            "source_slug": "nhb_residex",
            "title": "NHB RESIDEX City-Wise Housing Price Index (50 Cities)",
            "publisher": "National Housing Bank (NHB)",
            "source_classification": "official_government",
            "dataset_url": "https://residex.nhbonline.org.in/",
            "resource_identifier": "NHB-RESIDEX-50-CITIES",
            "data_category": "official_price_index",
            "geographic_resolution": "city",
            "temporal_coverage": "50-city coverage registry verified; numeric time series pending permission",
            "update_frequency": "quarterly",
            "access_method": "portal_interactive_export",
            "available_formats": ["XLSX", "CSV"],
            "license_name": "NHB Portal Terms & Copyright Disclaimer",
            "license_status": "restricted",
            "permitted_use": "NHB IP notice prohibits unauthorized reproduction/commercial distribution without written permission; held at metadata/coverage only.",
            "attribution_text": "Source: National Housing Bank (NHB) RESIDEX Portal",
            "approved_for_ingestion": False,
            "raw_dir": raw_dir / "nhb",
            "publication_date": None,
            "record_count": 0,
            "covered_geo_count": int(nhb_flagged_cities),
            "known_limitations": "Licence/redistribution restricted + portal requires interactive export + outbound HTTP blocked in sandbox; 0 HPI values ingested.",
        },
        {
            "dataset_key": "mospi_cpi_housing_urban_combined",
            "source_slug": "mospi",
            "title": "MoSPI eSankhyiki CPI Housing Index (Urban & Combined)",
            "publisher": "Ministry of Statistics and Programme Implementation (MoSPI)",
            "source_classification": "official_government",
            "dataset_url": "https://api.mospi.gov.in/api/getCPIIndex",
            "resource_identifier": "MOSPI-CPI-HOUSING-2012",
            "data_category": "cpi_housing_macro",
            "geographic_resolution": "state",
            "temporal_coverage": "Jan 2013 onwards (Base 2012=100; transitioning to 2024=100)",
            "update_frequency": "monthly",
            "access_method": "rest_api",
            "available_formats": ["JSON", "XLS"],
            "license_name": "MoSPI GSDD & NDSAP",
            "license_status": "verified",
            "permitted_use": "Research & public analytics with MoSPI attribution; strictly macro inflation index (never unit INR/sqft).",
            "attribution_text": "Source: MoSPI eSankhyiki — Consumer Price Index (Housing)",
            "approved_for_ingestion": True,
            "raw_dir": raw_dir / "mospi",
            "publication_date": None,
            "covered_geo_count": 0,
            "known_limitations": "Full API pagination requires `/api/users/usersignup` + short-lived access token; Rural CPI Housing excluded under 2012=100.",
        },
        {
            "dataset_key": "data_gov_in_pmay_urban_housing",
            "source_slug": "data_gov_in",
            "title": "data.gov.in Housing & Urban Development Resources (MoHUA / PMAY-U)",
            "publisher": "Open Government Data (OGD) Platform India / MoHUA",
            "source_classification": "official_public_dataset",
            "dataset_url": "https://www.data.gov.in/",
            "resource_identifier": "OGD-GODL-API-RESOURCE",
            "data_category": "infrastructure_reference",
            "geographic_resolution": "state",
            "temporal_coverage": "Pending registered DATA_GOV_IN_API_KEY & Resource UUID",
            "update_frequency": "irregular",
            "access_method": "rest_api",
            "available_formats": ["JSON", "CSV", "XML"],
            "license_name": "Government Open Data License - India (GODL-India)",
            "license_status": "verified",
            "permitted_use": "Permits commercial & non-commercial analytics with mandatory OGD attribution link.",
            "attribution_text": "Source: Open Government Data Platform India (data.gov.in) under GODL-India",
            "approved_for_ingestion": True,
            "raw_dir": raw_dir / "data_gov_in",
            "publication_date": None,
            "covered_geo_count": 0,
            "known_limitations": "Requires user DATA_GOV_IN_API_KEY (currently unset) and specific dataset Resource UUID; outbound HTTP blocked in sandbox.",
        },
        {
            "dataset_key": "state_rera_project_registry",
            "source_slug": "up_rera",
            "title": "State RERA Registered Projects Portal (UP RERA / MahaRERA)",
            "publisher": "State Real Estate Regulatory Authorities",
            "source_classification": "official_regulator",
            "dataset_url": "https://www.up-rera.in/",
            "resource_identifier": "RERA-PORTAL-ADAPTER",
            "data_category": "regulatory_rera",
            "geographic_resolution": "locality",
            "temporal_coverage": "Portal disclosure only (no bulk download acquired)",
            "update_frequency": "irregular",
            "access_method": "browser_portal_manual",
            "available_formats": ["HTML"],
            "license_name": "State Portal Terms / Anti-Bot Controls",
            "license_status": "restricted",
            "permitted_use": "Interactive portal lookup only; automated scraping or CAPTCHA bypass prohibited.",
            "attribution_text": "Source: Respective State RERA Authority Portals",
            "approved_for_ingestion": False,
            "publication_date": None,
            "record_count": 0,
            "covered_geo_count": 0,
            "known_limitations": "CAPTCHA & session protections; no sanctioned open bulk feed available.",
        },
        {
            "dataset_key": "licensed_residential_listings_and_rentals",
            "source_slug": "licensed_listings_api",
            "title": "Residential Property Listings & Rental Market Feed",
            "publisher": "Commercial Data Partner (Unconfigured)",
            "source_classification": "third_party",
            "dataset_url": "https://api.example-licensed-feed.invalid",
            "resource_identifier": "PARTNER-LISTINGS-RENTALS",
            "data_category": "asking_listings",
            "geographic_resolution": "locality",
            "temporal_coverage": "0 verified records acquired",
            "update_frequency": "daily",
            "access_method": "rest_api",
            "available_formats": ["JSON"],
            "license_name": "Commercial Licence Required (Unverified)",
            "license_status": "unverified",
            "permitted_use": "Ingestion blocked until commercial contract and API credentials are verified.",
            "attribution_text": "Commercial Property Data Feed (Unconfigured)",
            "approved_for_ingestion": False,
            "publication_date": None,
            "record_count": 0,
            "covered_geo_count": 0,
            "known_limitations": "Property prices/listings/rentals currently depend on 5-city NCR synthetic_demo data; 89-city live feed unconfigured.",
        },
    ]


def ensure_official_source_and_dataset_registry(db: Session) -> Dict[str, Any]:
    """
    Idempotently synchronizes DataSource provenance metadata and the OfficialDataset registry
    based strictly on verified repository/environment files and official portal rules.
    """
    now = _utcnow()
    sources_updated = 0
    datasets_created = 0
    datasets_updated = 0

    slug_to_source: Dict[str, DataSource] = {}
    for sdef in _source_definitions():
        ds = db.query(DataSource).filter(DataSource.slug == sdef["slug"]).first()
        if not ds:
            ds = DataSource(
                name=sdef["name"],
                slug=sdef["slug"],
                category=sdef["category"],
                base_url=sdef["base_url"],
                connector_type=sdef["connector_type"],
                connection_status=sdef.get("default_conn_status", "adapter_only"),
                verification_status=sdef.get("default_ver_status", "adapter_pending"),
                expected_cadence_hours=sdef["expected_cadence_hours"],
                source_attribution=sdef["source_attribution"],
                publisher_organization=sdef["publisher_organization"],
                source_classification=sdef["source_classification"],
                license_status=sdef["license_status"],
                permitted_use_notes=sdef["permitted_use_notes"],
                auth_required=sdef["auth_required"],
                is_configured=bool(sdef.get("default_configured", False)),
                robots_respected=True,
                license_notes=sdef["license_notes"],
                last_checked_at=now,
                last_success_at=now if sdef.get("default_configured") else None,
            )
            db.add(ds)
            db.flush()
            sources_updated += 1
        else:
            ds.publisher_organization = sdef["publisher_organization"]
            ds.source_classification = sdef["source_classification"]
            ds.license_status = sdef["license_status"]
            ds.permitted_use_notes = sdef["permitted_use_notes"]
            if not ds.source_attribution:
                ds.source_attribution = sdef["source_attribution"]
            if not ds.license_notes:
                ds.license_notes = sdef["license_notes"]
            sources_updated += 1
        slug_to_source[ds.slug] = ds

    settings = get_settings()
    for ddef in _dataset_definitions(db):
        ds = slug_to_source[ddef["source_slug"]]
        row = db.query(OfficialDataset).filter(OfficialDataset.dataset_key == ddef["dataset_key"]).first()

        local_path: Optional[Path] = ddef.get("local_path")
        raw_dir: Optional[Path] = ddef.get("raw_dir")
        raw_files: List[Path] = []
        if raw_dir and raw_dir.exists():
            raw_files = sorted(
                p for p in raw_dir.iterdir() if p.is_file() and p.suffix.lower() in {".csv", ".xlsx", ".json", ".xml"}
            )

        checksum: Optional[str] = None
        rel_local: Optional[str] = None
        file_bytes: Optional[int] = None
        acq_status = "discovered"

        if local_path and local_path.exists():
            checksum = file_sha256(local_path)
            rel_local = _rel_path(local_path)
            file_bytes = int(local_path.stat().st_size)
            acq_status = "approved_for_ingestion" if (ddef["license_status"] == "verified" and ddef["approved_for_ingestion"]) else "licence_verified"
        elif raw_files:
            primary = raw_files[0]
            checksum = file_sha256(primary)
            rel_local = _rel_path(primary)
            file_bytes = int(primary.stat().st_size)
            if ddef["license_status"] == "verified" and ddef["approved_for_ingestion"]:
                acq_status = "checksum_verified"
            else:
                acq_status = "access_restricted"
        else:
            if ddef["source_slug"] == "data_gov_in" and not settings.DATA_GOV_IN_API_KEY:
                acq_status = "auth_required"
            elif ddef["source_slug"] == "licensed_listings_api" and not settings.LICENSED_LISTINGS_API_KEY:
                acq_status = "auth_required"
            elif ddef["source_slug"] == "mospi":
                acq_status = "auth_required"
            elif ddef["license_status"] == "restricted":
                acq_status = "access_restricted"
            elif ddef["access_method"] == "portal_interactive_export":
                acq_status = "access_restricted"
            elif ddef["license_status"] == "verified":
                acq_status = "licence_verified"

        record_cnt = int(ddef.get("record_count", row.record_count if row else 0))
        covered_cnt = int(ddef.get("covered_geo_count", row.covered_geo_count if row else 0))
        dyn_temporal = ddef["temporal_coverage"]
        dyn_limitations = ddef["known_limitations"]
        if ddef["dataset_key"] == "rbi_dbie_hpi_18_cities":
            city_rbi_cnt = (
                db.query(func.count(MarketIndex.id))
                .filter(MarketIndex.is_synthetic.is_(False), MarketIndex.city_id.isnot(None), MarketIndex.index_series.like("RBI_%"))
                .scalar()
                or 0
            )
            record_cnt = int(city_rbi_cnt)
            covered_cnt = int(
                db.query(func.count(func.distinct(MarketIndex.city_id)))
                .filter(MarketIndex.is_synthetic.is_(False), MarketIndex.city_id.isnot(None), MarketIndex.index_series.like("RBI_%"))
                .scalar()
                or 0
            )
            if city_rbi_cnt > 0:
                min_p, max_p, latest_ts = (
                    db.query(
                        func.min(MarketIndex.period_date),
                        func.max(MarketIndex.period_date),
                        func.max(MarketIndex.collection_timestamp),
                    )
                    .filter(
                        MarketIndex.is_synthetic.is_(False),
                        MarketIndex.city_id.isnot(None),
                        MarketIndex.index_series.like("RBI_%"),
                    )
                    .first()
                )
                if min_p and max_p:
                    dyn_temporal = f"{min_p.isoformat()} to {max_p.isoformat()} (FY 2008-09, 2010-11 & 2022-23 base series)"
                dyn_limitations = (
                    f"{covered_cnt} of 18 RBI HPI cities ingested ({city_rbi_cnt} city rows + All-India series); "
                    "18 Gautam Buddha Nagar district rows quarantined (unsplit); aggregate index only."
                )
                ds.connection_status = "connected"
                ds.is_configured = True
                ds.last_error = None
                if ds.license_status == "verified":
                    ds.verification_status = "verified_official"
                ds.last_success_at = ds.last_success_at or latest_ts or now
                ds.last_checked_at = now
        elif ddef["dataset_key"] == "mospi_cpi_housing_urban_combined":
            cpi_cnt = (
                db.query(func.count(EconomicIndicator.id))
                .filter(EconomicIndicator.is_synthetic.is_(False), EconomicIndicator.indicator_code.like("MOSPI_CPI_%"))
                .scalar()
                or 0
            )
            record_cnt = int(cpi_cnt)
            covered_cnt = int(
                db.query(func.count(func.distinct(EconomicIndicator.geography)))
                .filter(EconomicIndicator.is_synthetic.is_(False), EconomicIndicator.indicator_code.like("MOSPI_CPI_%"))
                .scalar()
                or 0
            )
            if cpi_cnt > 0:
                min_c, max_c, latest_c_ts = (
                    db.query(
                        func.min(EconomicIndicator.period_date),
                        func.max(EconomicIndicator.period_date),
                        func.max(EconomicIndicator.collection_timestamp),
                    )
                    .filter(
                        EconomicIndicator.is_synthetic.is_(False),
                        EconomicIndicator.indicator_code.like("MOSPI_CPI_%"),
                    )
                    .first()
                )
                if min_c and max_c:
                    dyn_temporal = f"{min_c.isoformat()} to {max_c.isoformat()} (Base 2012=100; {covered_cnt} geographies; Urban)"
                dyn_limitations = (
                    f"{cpi_cnt} verified state/UT/All-India CPI Housing rows ingested across {covered_cnt} geographies; "
                    "Combined-sector state null rows & Jan-May 2013 overlapping back-series revisions quarantined."
                )
                ds.connection_status = "connected"
                ds.is_configured = True
                ds.last_error = None
                if ds.license_status == "verified":
                    ds.verification_status = "verified_official"
                ds.last_success_at = ds.last_success_at or latest_c_ts or now
                ds.last_checked_at = now

        if row and row.acquisition_status in {"validation_passed", "approved_for_ingestion", "quarantined"} and not (local_path and local_path.exists()):
            # Preserve prior pipeline outcome when raw files already passed/quarantined
            if raw_files:
                acq_status = row.acquisition_status

        if not row:
            is_baseline_official = bool(
                ddef["approved_for_ingestion"]
                and ddef["license_status"] == "verified"
                and str(ddef["source_classification"]).startswith("official_")
            )
            row = OfficialDataset(
                dataset_key=ddef["dataset_key"],
                source_id=ds.id,
                title=ddef["title"],
                publisher=ddef["publisher"],
                source_classification=ddef["source_classification"],
                dataset_url=ddef["dataset_url"],
                resource_identifier=ddef.get("resource_identifier"),
                data_category=ddef["data_category"],
                geographic_resolution=ddef["geographic_resolution"],
                temporal_coverage=dyn_temporal,
                update_frequency=ddef["update_frequency"],
                access_method=ddef["access_method"],
                available_formats_json=ddef["available_formats"],
                license_name=ddef["license_name"],
                license_status=ddef["license_status"],
                permitted_use=ddef["permitted_use"],
                attribution_text=ddef["attribution_text"],
                approved_for_ingestion=bool(ddef["approved_for_ingestion"]),
                authorization_review_status="approved" if is_baseline_official else "unreviewed",
                approved_by_email="system-d3-baseline@prophecy.ai" if is_baseline_official else None,
                approved_at=now if is_baseline_official else None,
                allow_storage=is_baseline_official,
                allow_commercial_use=False,
                licensing_evidence_summary=(
                    "D2/D3 built-in official authority dataset baseline" if is_baseline_official else ""
                ),
                acquisition_status=acq_status,
                publication_date=ddef.get("publication_date"),
                last_retrieved_at=now if rel_local else None,
                last_verified_at=now if (ddef["license_status"] == "verified") else None,
                sha256_checksum=checksum,
                local_file_path=rel_local,
                file_size_bytes=file_bytes,
                record_count=record_cnt,
                covered_geo_count=covered_cnt,
                known_limitations=dyn_limitations,
                metadata_json={"raw_files_detected": len(raw_files)},
            )
            db.add(row)
            datasets_created += 1
        else:
            is_baseline_official = bool(
                ddef["approved_for_ingestion"]
                and ddef["license_status"] == "verified"
                and str(ddef["source_classification"]).startswith("official_")
            )
            row.source_id = ds.id
            row.title = ddef["title"]
            row.publisher = ddef["publisher"]
            row.source_classification = ddef["source_classification"]
            row.dataset_url = ddef["dataset_url"]
            row.resource_identifier = ddef.get("resource_identifier")
            row.data_category = ddef["data_category"]
            row.geographic_resolution = ddef["geographic_resolution"]
            row.temporal_coverage = dyn_temporal
            row.update_frequency = ddef["update_frequency"]
            row.access_method = ddef["access_method"]
            row.available_formats_json = ddef["available_formats"]
            row.license_name = ddef["license_name"]
            row.license_status = ddef["license_status"]
            row.permitted_use = ddef["permitted_use"]
            row.attribution_text = ddef["attribution_text"]
            row.approved_for_ingestion = bool(ddef["approved_for_ingestion"])
            if is_baseline_official and row.authorization_review_status == "unreviewed":
                row.authorization_review_status = "approved"
                row.approved_by_email = "system-d3-baseline@prophecy.ai"
                row.approved_at = row.approved_at or now
                row.allow_storage = True
                row.allow_commercial_use = False
                if not row.licensing_evidence_summary:
                    row.licensing_evidence_summary = "D2/D3 built-in official authority dataset baseline"
            row.acquisition_status = acq_status
            if ddef.get("publication_date"):
                row.publication_date = ddef["publication_date"]
            if checksum:
                row.sha256_checksum = checksum
                row.local_file_path = rel_local
                row.file_size_bytes = file_bytes
                row.last_retrieved_at = row.last_retrieved_at or now
            if ddef["license_status"] == "verified":
                row.last_verified_at = row.last_verified_at or now
            row.record_count = record_cnt
            row.covered_geo_count = covered_cnt
            row.known_limitations = dyn_limitations
            row.metadata_json = {**(row.metadata_json or {}), "raw_files_detected": len(raw_files)}
            datasets_updated += 1

    db.commit()
    return {
        "sources_updated": sources_updated,
        "datasets_created": datasets_created,
        "datasets_updated": datasets_updated,
        "total_datasets": db.query(func.count(OfficialDataset.id)).scalar() or 0,
    }


def _parse_optional_expiry(raw_val: Any) -> Optional[datetime]:
    if not raw_val:
        return None
    s = str(raw_val).strip()
    if not s:
        return None
    try:
        if len(s) == 10 and s[4] == "-" and s[7] == "-":
            d = date.fromisoformat(s)
            return datetime(d.year, d.month, d.day, 23, 59, 59, tzinfo=timezone.utc)
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def get_dataset_authorization_state(dataset: OfficialDataset) -> Dict[str, Any]:
    """
    Computes live licence, review-signoff, expiry/revocation, and storage vs commercial permission state.
    Operator-submitted licensing metadata (`pending_review`/`unreviewed`) never grants ingestion permission
    without explicit reviewed approval (`authorization_review_status == 'approved'`).
    """
    meta = dataset.metadata_json if isinstance(dataset.metadata_json, dict) else {}
    col_exp = getattr(dataset, "license_expires_at", None)
    exp_raw = meta.get("license_expires_at") or meta.get("expires_at") or (col_exp.isoformat() if col_exp else None)
    exp_dt = col_exp if isinstance(col_exp, datetime) else _parse_optional_expiry(exp_raw)
    if exp_dt is not None and exp_dt.tzinfo is None:
        exp_dt = exp_dt.replace(tzinfo=timezone.utc)

    rev_status = (getattr(dataset, "authorization_review_status", None) or "unreviewed").strip().lower()
    is_expired = bool(exp_dt is not None and exp_dt <= _utcnow()) or dataset.license_status == "expired"
    is_revoked = (
        bool(meta.get("revoked_at"))
        or dataset.license_status == "revoked"
        or rev_status == "revoked"
    )
    approved_by_email = getattr(dataset, "approved_by_email", None)
    approved_at = getattr(dataset, "approved_at", None)
    is_reviewed_approved = (
        rev_status == "approved"
        and bool(approved_by_email)
        and approved_at is not None
    )

    col_storage = getattr(dataset, "allow_storage", None)
    col_comm = getattr(dataset, "allow_commercial_use", None)
    raw_storage = bool(col_storage) if col_storage is not None else bool(meta.get("allow_storage", False))
    raw_comm = bool(col_comm) if col_comm is not None else bool(meta.get("allow_commercial_use", False))

    permitted = bool(
        dataset.approved_for_ingestion
        and dataset.license_status == "verified"
        and is_reviewed_approved
        and raw_storage
        and not is_expired
        and not is_revoked
    )
    return {
        "permitted": permitted,
        "authorization_review_status": rev_status,
        "approved_by_email": approved_by_email,
        "approved_at": approved_at.isoformat() if isinstance(approved_at, datetime) else approved_at,
        "is_expired": is_expired,
        "is_revoked": is_revoked,
        "license_expires_at": exp_raw,
        "allow_storage": bool(raw_storage and permitted),
        "allow_commercial_use": bool(raw_comm and permitted),
        "licensing_evidence": getattr(dataset, "licensing_evidence_summary", None) or meta.get("licensing_evidence"),
    }


def is_ingestion_permitted(dataset: OfficialDataset) -> bool:
    """Licence and permission gate: blocks ingestion if licence is restricted, unverified, expired, or revoked."""
    return bool(get_dataset_authorization_state(dataset)["permitted"])


def attempt_lawful_dataset_acquisition(
    db: Session,
    dataset_key: str,
    probe_live_url: bool = False,
    local_import_file: Optional[Path] = None,
    timeout_seconds: float = 8.0,
) -> Dict[str, Any]:
    """
    Executes a bounded, lawful acquisition check/import attempt for a registered OfficialDataset:
    - Enforces licence verification gating before accepting any data.
    - Detects duplicate raw files via SHA-256 without overwriting existing files.
    - When `probe_live_url=True`, checks public SSRF-validated endpoints honestly without bypassing
      CAPTCHAs, auth gates, or sandbox/network restrictions.
    """
    ensure_official_source_and_dataset_registry(db)
    ds_row = db.query(OfficialDataset).filter(OfficialDataset.dataset_key == dataset_key).first()
    if not ds_row:
        raise ValueError(f"Unknown dataset_key: {dataset_key}")

    src = db.query(DataSource).filter(DataSource.id == ds_row.source_id).first()
    started = _utcnow()
    settings = get_settings()

    # Check if already blocked by licence, expiry, revocation, or credentials
    auth_state = get_dataset_authorization_state(ds_row)
    if not auth_state["permitted"]:
        status = (
            "access_restricted"
            if ds_row.license_status in {"restricted", "expired", "revoked"} or auth_state["is_expired"] or auth_state["is_revoked"]
            else "auth_required"
        )
        msg = (
            f"Licence gate blocked ingestion (license_status={ds_row.license_status}, "
            f"expired={auth_state['is_expired']}, revoked={auth_state['is_revoked']}): {ds_row.permitted_use}"
        )
        attempt = AcquisitionAttempt(
            dataset_id=ds_row.id,
            source_id=ds_row.source_id,
            attempted_at=started,
            completed_at=_utcnow(),
            attempt_mode="licence_gate_check",
            status=status,
            target_url=ds_row.dataset_url,
            error_summary=msg[:500],
            diagnostics_json={"license_status": ds_row.license_status, "approved_for_ingestion": ds_row.approved_for_ingestion},
        )
        db.add(attempt)
        ds_row.acquisition_status = status
        db.commit()
        return {"dataset_key": dataset_key, "status": status, "error": msg, "attempt_id": attempt.id}

    # If a local raw file path is supplied, verify checksum and duplicate download protection
    if local_import_file is not None:
        if not local_import_file.exists() or not local_import_file.is_file():
            attempt = AcquisitionAttempt(
                dataset_id=ds_row.id,
                source_id=ds_row.source_id,
                attempted_at=started,
                completed_at=_utcnow(),
                attempt_mode="offline_bulk",
                status="unavailable",
                target_url=str(local_import_file),
                error_summary=f"Raw file not found: {local_import_file.name}",
            )
            db.add(attempt)
            ds_row.acquisition_status = "unavailable"
            db.commit()
            return {"dataset_key": dataset_key, "status": "unavailable", "attempt_id": attempt.id}

        digest = file_sha256(local_import_file)
        is_dup = bool(ds_row.sha256_checksum and ds_row.sha256_checksum == digest)
        rel = _rel_path(local_import_file)
        ds_row.sha256_checksum = digest
        ds_row.local_file_path = rel
        ds_row.file_size_bytes = int(local_import_file.stat().st_size)
        ds_row.last_retrieved_at = started
        ds_row.acquisition_status = "checksum_verified"
        attempt = AcquisitionAttempt(
            dataset_id=ds_row.id,
            source_id=ds_row.source_id,
            attempted_at=started,
            completed_at=_utcnow(),
            attempt_mode="offline_bulk",
            status="checksum_verified",
            target_url=ds_row.dataset_url,
            local_file_path=rel,
            sha256_checksum=digest,
            is_duplicate_download=is_dup,
            diagnostics_json={"file_size_bytes": ds_row.file_size_bytes, "duplicate_checksum": is_dup},
        )
        db.add(attempt)
        if src:
            src.last_checked_at = started
        db.commit()
        return {
            "dataset_key": dataset_key,
            "status": "checksum_verified",
            "sha256_checksum": digest,
            "is_duplicate_download": is_dup,
            "local_file_path": rel,
            "attempt_id": attempt.id,
        }

    # Check auth requirements before hitting external network
    if ds_row.source_classification == "official_public_dataset" and ds_row.dataset_key == "data_gov_in_pmay_urban_housing":
        if not settings.DATA_GOV_IN_API_KEY:
            msg = "DATA_GOV_IN_API_KEY is not configured; cannot authenticate against api.data.gov.in."
            attempt = AcquisitionAttempt(
                dataset_id=ds_row.id,
                source_id=ds_row.source_id,
                attempted_at=started,
                completed_at=_utcnow(),
                attempt_mode="api_query",
                status="auth_required",
                target_url=ds_row.dataset_url,
                error_summary=msg,
                diagnostics_json={"credential_present": False},
            )
            db.add(attempt)
            ds_row.acquisition_status = "auth_required"
            db.commit()
            return {"dataset_key": dataset_key, "status": "auth_required", "error": msg, "attempt_id": attempt.id}

    if not probe_live_url:
        status = ds_row.acquisition_status
        attempt = AcquisitionAttempt(
            dataset_id=ds_row.id,
            source_id=ds_row.source_id,
            attempted_at=started,
            completed_at=_utcnow(),
            attempt_mode="local_reference_sync" if ds_row.local_file_path else "health_probe",
            status=status,
            target_url=ds_row.dataset_url,
            local_file_path=ds_row.local_file_path,
            sha256_checksum=ds_row.sha256_checksum,
            diagnostics_json={"probe_live_url": False, "record_count": ds_row.record_count},
        )
        db.add(attempt)
        db.commit()
        return {"dataset_key": dataset_key, "status": status, "attempt_id": attempt.id}

    # Live HTTP reachability probe (only when explicitly requested, strictly SSRF-checked & honest)
    parsed = urlparse(ds_row.dataset_url)
    if parsed.scheme not in {"http", "https"}:
        attempt = AcquisitionAttempt(
            dataset_id=ds_row.id,
            source_id=ds_row.source_id,
            attempted_at=started,
            completed_at=_utcnow(),
            attempt_mode="live_http",
            status="unavailable",
            target_url=ds_row.dataset_url,
            error_summary="Non-HTTP target cannot be probed over HTTP.",
        )
        db.add(attempt)
        db.commit()
        return {"dataset_key": dataset_key, "status": "unavailable", "attempt_id": attempt.id}

    try:
        validate_external_url(ds_row.dataset_url)
        with httpx.Client(timeout=timeout_seconds, follow_redirects=False) as client:
            resp = client.head(ds_row.dataset_url, headers={"User-Agent": "ProphecyAIBot/1.0"})
        http_code = resp.status_code
        if http_code in {401, 403}:
            probe_status = "access_restricted"
            err = f"HTTP {http_code} returned while checking {parsed.netloc} (access/environment policy restricted)."
        elif http_code >= 400:
            probe_status = "unavailable"
            err = f"HTTP {http_code} returned by {parsed.netloc}."
        else:
            probe_status = "metadata_verified"
            err = None
    except Exception as exc:
        http_code = None
        probe_status = "unavailable"
        err = redact_secrets(str(exc))[:450]

    attempt = AcquisitionAttempt(
        dataset_id=ds_row.id,
        source_id=ds_row.source_id,
        attempted_at=started,
        completed_at=_utcnow(),
        attempt_mode="live_http",
        status=probe_status,
        http_status_code=http_code,
        target_url=ds_row.dataset_url,
        error_summary=err,
        diagnostics_json={"http_status_code": http_code},
    )
    db.add(attempt)
    if probe_status in {"access_restricted", "unavailable"} and not ds_row.local_file_path:
        ds_row.acquisition_status = probe_status
    if src:
        src.last_checked_at = started
        if err:
            src.last_error = err
    db.commit()
    return {
        "dataset_key": dataset_key,
        "status": probe_status,
        "http_status_code": http_code,
        "error": err,
        "attempt_id": attempt.id,
    }


def compute_geographic_coverage_matrix(db: Session) -> Dict[str, Any]:
    """
    Computes true-resolution India-wide geographic coverage across States/UTs (36),
    Districts (85), Cities (89), and Localities (23). Never disaggregates state macro
    indicators to cities or city indices to localities.
    """
    states = db.query(State).order_by(State.name.asc()).all()
    state_by_id = {s.id: s for s in states}
    districts = db.query(District).all()
    cities = db.query(City).order_by(City.name.asc()).all()
    localities = db.query(Locality).all()

    # Census 2011 state indicators (exact state geography match)
    census_states = {
        geo
        for (geo,) in (
            db.query(EconomicIndicator.geography)
            .filter(EconomicIndicator.is_synthetic.is_(False), EconomicIndicator.data_origin == "census_of_india_2011")
            .distinct()
            .all()
        )
    }

    # City-level counts (strictly separated: official index vs infra vs verified market vs synthetic market)
    official_idx_by_city = {
        cid: int(cnt)
        for cid, cnt in (
            db.query(MarketIndex.city_id, func.count(MarketIndex.id))
            .filter(MarketIndex.is_synthetic.is_(False), MarketIndex.city_id.isnot(None))
            .group_by(MarketIndex.city_id)
            .all()
        )
    }
    national_rbi_cnt = (
        db.query(func.count(MarketIndex.id))
        .filter(MarketIndex.is_synthetic.is_(False), MarketIndex.city_id.is_(None))
        .scalar()
        or 0
    )
    infra_by_city = {
        cid: int(cnt)
        for cid, cnt in (
            db.query(InfrastructureProject.city_id, func.count(InfrastructureProject.id))
            .filter(InfrastructureProject.is_synthetic.is_(False))
            .group_by(InfrastructureProject.city_id)
            .all()
        )
    }
    verified_obs_by_city = {
        cid: int(cnt)
        for cid, cnt in (
            db.query(MarketObservation.city_id, func.count(MarketObservation.id))
            .filter(MarketObservation.is_synthetic.is_(False))
            .group_by(MarketObservation.city_id)
            .all()
        )
    }
    synth_obs_by_city = {
        cid: int(cnt)
        for cid, cnt in (
            db.query(MarketObservation.city_id, func.count(MarketObservation.id))
            .filter(MarketObservation.is_synthetic.is_(True))
            .group_by(MarketObservation.city_id)
            .all()
        )
    }
    verified_listings_by_city = {
        cid: int(cnt)
        for cid, cnt in (
            db.query(Locality.city_id, func.count(PropertyListing.id))
            .join(PropertyListing, PropertyListing.locality_id == Locality.id)
            .filter(PropertyListing.is_synthetic.is_(False))
            .group_by(Locality.city_id)
            .all()
        )
    }
    verified_txns_by_city = {
        cid: int(cnt)
        for cid, cnt in (
            db.query(Locality.city_id, func.count(Transaction.id))
            .join(Transaction, Transaction.locality_id == Locality.id)
            .filter(Transaction.is_synthetic.is_(False))
            .group_by(Locality.city_id)
            .all()
        )
    }
    verified_rentals_by_city = {
        cid: int(cnt)
        for cid, cnt in (
            db.query(RentalObservation.city_id, func.count(RentalObservation.id))
            .filter(RentalObservation.is_synthetic.is_(False))
            .group_by(RentalObservation.city_id)
            .all()
        )
    }
    locs_by_city: Dict[int, int] = {}
    for loc in localities:
        locs_by_city[loc.city_id] = locs_by_city.get(loc.city_id, 0) + 1

    orphan_districts = [d.id for d in districts if d.state_id not in state_by_id]
    orphan_cities = [c.id for c in cities if c.state_id not in state_by_id]
    city_ids = {c.id for c in cities}
    orphan_localities = [l.id for l in localities if l.city_id not in city_ids]

    city_rows: List[Dict[str, Any]] = []
    for c in cities:
        st = state_by_id.get(c.state_id)
        st_name = st.name if st else "Unknown"
        has_state_census = st_name in census_states
        v_obs = verified_obs_by_city.get(c.id, 0)
        v_list = verified_listings_by_city.get(c.id, 0)
        v_txn = verified_txns_by_city.get(c.id, 0)
        v_rent = verified_rentals_by_city.get(c.id, 0)
        v_idx = official_idx_by_city.get(c.id, 0)
        v_infra = infra_by_city.get(c.id, 0)
        s_obs = synth_obs_by_city.get(c.id, 0)

        if v_obs > 0 or v_list > 0 or v_txn > 0 or v_rent > 0:
            market_status = "verified_market_data"
        elif v_idx > 0 or v_infra > 0:
            market_status = "official_reference_only" if s_obs == 0 else "official_reference_plus_synthetic_demo"
        elif s_obs > 0:
            market_status = "synthetic_demo_only"
        else:
            market_status = "geographic_only"

        city_rows.append(
            {
                "city_id": c.id,
                "city_name": c.name,
                "state_id": c.state_id,
                "state_name": st_name,
                "region": st.region if st else "Unknown",
                "rbi_hpi_covered": bool(c.rbi_hpi_covered),
                "nhb_residex_covered": bool(c.nhb_residex_covered),
                "smart_city_covered": bool(c.smart_city),
                "state_census_2011_available": has_state_census,
                "localities_count": locs_by_city.get(c.id, 0),
                "official_city_index_rows": v_idx,
                "official_infra_projects": v_infra,
                "verified_listings": v_list,
                "verified_transactions": v_txn,
                "verified_market_observations": v_obs,
                "verified_rentals": v_rent,
                "synthetic_market_observations": s_obs,
                "coverage_classification": market_status,
            }
        )

    return {
        "summary": {
            "states_uts_total": len(states),
            "states_with_census_2011": len(census_states),
            "states_missing_census_2011": [s.name for s in states if s.name not in census_states],
            "districts_total": len(districts),
            "cities_total": len(cities),
            "localities_total": len(localities),
            "national_rbi_hpi_rows": int(national_rbi_cnt),
            "cities_with_rbi_hpi_flag": sum(1 for c in cities if c.rbi_hpi_covered),
            "cities_with_nhb_residex_flag": sum(1 for c in cities if c.nhb_residex_covered),
            "cities_with_official_city_index_values": sum(1 for r in city_rows if r["official_city_index_rows"] > 0),
            "cities_with_official_infra": sum(1 for r in city_rows if r["official_infra_projects"] > 0),
            "cities_with_verified_property_or_rental_data": sum(
                1
                for r in city_rows
                if r["verified_listings"] + r["verified_transactions"] + r["verified_market_observations"] + r["verified_rentals"] > 0
            ),
            "cities_synthetic_demo_only": sum(1 for r in city_rows if r["coverage_classification"] == "synthetic_demo_only"),
            "cities_geographic_only": sum(1 for r in city_rows if r["coverage_classification"] == "geographic_only"),
            "integrity_checks": {
                "orphan_districts": len(orphan_districts),
                "orphan_cities": len(orphan_cities),
                "orphan_localities": len(orphan_localities),
            },
        },
        "cities": city_rows,
    }


def _is_bare_url_evidence(text: str) -> bool:
    s = (text or "").strip()
    if not s:
        return True
    low = s.lower()
    if (low.startswith("http://") or low.startswith("https://")) and " " not in s:
        return True
    return False


def register_authorized_dataset(
    db: Session,
    *,
    source_slug: str,
    dataset_key: str,
    title: str,
    publisher: str,
    data_category: str,
    geographic_resolution: str,
    license_name: str,
    permitted_use: str,
    attribution_text: str,
    dataset_url: str = "https://partner-feed.authorized.local",
    license_status: str = "verified",
    approved_for_ingestion: bool = False,
    licensing_evidence: Optional[str] = None,
    allow_storage: bool = False,
    allow_commercial_use: bool = False,
    license_expires_at: Optional[str] = None,
    revocation_reason: Optional[str] = None,
    submitted_by_email: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Registers or updates operator-submitted dataset licensing metadata under an existing DataSource.
    Strictly distinguishes submitted metadata (`pending_review`) from explicit admin review sign-off:
    - Never grants `approved_for_ingestion=True` or `authorization_review_status='approved'` automatically.
    - Never accepts a raw URL or arbitrary unreviewed string in `licensing_evidence` as proof of permission.
    - Requires a subsequent `review_dataset_authorization` decision before official imports are permitted.
    """
    ensure_official_source_and_dataset_registry(db)
    src = db.query(DataSource).filter(DataSource.slug == source_slug).first()
    if not src:
        raise ValueError(f"Unknown registered DataSource slug '{source_slug}'.")

    allowed_cats = {
        "asking_listings",
        "registered_transactions",
        "market_observations",
        "rental_observations",
        "official_price_index",
        "cpi_housing_macro",
    }
    if data_category not in allowed_cats:
        raise ValueError(f"Unsupported data_category '{data_category}'. Allowed: {sorted(allowed_cats)}")
    allowed_lic_statuses = {"verified", "restricted", "unverified", "expired", "revoked"}
    if license_status not in allowed_lic_statuses:
        raise ValueError(f"Unsupported license_status '{license_status}'. Allowed: {sorted(allowed_lic_statuses)}")
    if not license_name.strip() or not permitted_use.strip() or not attribution_text.strip():
        raise ValueError("Documented license_name, permitted_use, and attribution_text are strictly required.")

    parsed_url = urlparse(dataset_url.strip())
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
        raise ValueError("dataset_url must be a valid http:// or https:// URL.")

    if license_status != "verified" and approved_for_ingestion:
        raise ValueError(
            f"Cannot request approved_for_ingestion=True while license_status='{license_status}'."
        )

    exp_dt = _parse_optional_expiry(license_expires_at)
    if license_expires_at and exp_dt is None:
        raise ValueError("Invalid license_expires_at format (expected ISO-8601 date or datetime).")
    if exp_dt is not None and exp_dt <= _utcnow() and approved_for_ingestion:
        raise ValueError("Cannot request authorization with an already-expired licence date.")

    existing = db.query(OfficialDataset).filter(OfficialDataset.dataset_key == dataset_key).first()
    now = _utcnow()
    prev_meta = dict(existing.metadata_json or {}) if existing and isinstance(existing.metadata_json, dict) else {}
    submitted_evidence = (licensing_evidence or "").strip()
    new_review_status = "revoked" if license_status == "revoked" else "pending_review"
    new_meta = {
        **prev_meta,
        "submitted_metadata": {
            "submitted_by_email": submitted_by_email,
            "submitted_at": now.isoformat(),
            "requested_allow_storage": bool(allow_storage),
            "requested_allow_commercial_use": bool(allow_commercial_use),
            "requested_license_status": license_status,
            "submitted_evidence": submitted_evidence[:400] if submitted_evidence else None,
        },
        "licensing_evidence": (submitted_evidence or f"Operator submission ({license_name}): awaiting review")[:400],
        "allow_storage": False,
        "allow_commercial_use": False,
        "license_expires_at": license_expires_at,
        "revoked_at": now.isoformat() if license_status == "revoked" else None,
        "revocation_reason": revocation_reason[:240] if (revocation_reason and license_status == "revoked") else None,
    }
    ev_summary = (
        f"Operator-submitted (unreviewed): {submitted_evidence[:320]}"
        if submitted_evidence
        else f"Operator-submitted (unreviewed): {license_name[:120]}"
    )

    if existing:
        existing.source_id = src.id
        existing.title = title[:220]
        existing.publisher = publisher[:180]
        existing.data_category = data_category
        existing.geographic_resolution = geographic_resolution[:32]
        existing.dataset_url = dataset_url[:500]
        existing.license_name = license_name[:160]
        existing.license_status = license_status
        existing.permitted_use = permitted_use
        existing.attribution_text = attribution_text[:300]
        existing.approved_for_ingestion = False
        existing.authorization_review_status = new_review_status
        existing.approved_by_user_id = None
        existing.approved_by_email = None
        existing.approved_at = None
        existing.allow_storage = False
        existing.allow_commercial_use = False
        existing.license_expires_at = exp_dt
        existing.licensing_evidence_summary = ev_summary
        existing.acquisition_status = "access_restricted" if license_status in {"restricted", "expired", "revoked"} else "licence_review_required"
        existing.metadata_json = new_meta
        row = existing
        action = "updated"
    else:
        row = OfficialDataset(
            dataset_key=dataset_key[:100],
            source_id=src.id,
            title=title[:220],
            publisher=publisher[:180],
            source_classification=src.source_classification or "third_party",
            dataset_url=dataset_url[:500],
            data_category=data_category,
            geographic_resolution=geographic_resolution[:32],
            temporal_coverage="Awaiting authorization review",
            update_frequency="on_demand",
            access_method="manual_authorized_import",
            available_formats_json=["CSV", "JSON", "XLSX"],
            license_name=license_name[:160],
            license_status=license_status,
            permitted_use=permitted_use,
            attribution_text=attribution_text[:300],
            approved_for_ingestion=False,
            authorization_review_status=new_review_status,
            approved_by_user_id=None,
            approved_by_email=None,
            approved_at=None,
            allow_storage=False,
            allow_commercial_use=False,
            license_expires_at=exp_dt,
            licensing_evidence_summary=ev_summary,
            acquisition_status="access_restricted" if license_status in {"restricted", "expired", "revoked"} else "licence_review_required",
            last_verified_at=None,
            metadata_json=new_meta,
            known_limitations="Ingested only after explicit admin authorization review & validated provenance.",
        )
        db.add(row)
        action = "created"

    db.commit()
    db.refresh(row)
    auth_out = get_dataset_authorization_state(row)
    return {
        "action": action,
        "dataset_key": row.dataset_key,
        "source_slug": src.slug,
        "data_category": row.data_category,
        "license_status": row.license_status,
        "authorization_review_status": auth_out["authorization_review_status"],
        "approved_for_ingestion": bool(row.approved_for_ingestion),
        "is_ingestion_permitted": auth_out["permitted"],
        "allow_storage": auth_out["allow_storage"],
        "allow_commercial_use": auth_out["allow_commercial_use"],
        "approved_by_email": auth_out["approved_by_email"],
        "approved_at": auth_out["approved_at"],
        "license_expires_at": auth_out["license_expires_at"],
        "licensing_evidence": auth_out["licensing_evidence"],
        "acquisition_status": row.acquisition_status,
    }


def review_dataset_authorization(
    db: Session,
    *,
    dataset_key: str,
    reviewer_user_id: Optional[int],
    reviewer_email: str,
    decision: str,
    allow_storage: bool,
    allow_commercial_use: bool,
    evidence_reference: str,
    review_notes: str,
    license_expires_at: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Explicit administrator review step required before an OfficialDataset can ingest data.
    Records who reviewed/approved, when, exact storage/commercial permissions granted,
    and rejects bare URLs or empty evidence references.
    """
    ensure_official_source_and_dataset_registry(db)
    ds_row = db.query(OfficialDataset).filter(OfficialDataset.dataset_key == dataset_key).first()
    if not ds_row:
        raise ValueError(f"Unknown dataset_key '{dataset_key}'.")

    norm_decision = (decision or "").strip().lower()
    if norm_decision not in {"approve", "reject", "revoke"}:
        raise ValueError("decision must be one of: approve, reject, revoke.")

    ev_clean = (evidence_reference or "").strip()
    notes_clean = (review_notes or "").strip()
    if len(ev_clean) < 8 or _is_bare_url_evidence(ev_clean):
        raise ValueError(
            "evidence_reference must document reviewed licensing authority/contract/terms (>=8 chars) and cannot be merely a bare URL."
        )
    if len(notes_clean) < 10:
        raise ValueError("review_notes (>=10 chars) explaining permission scope are required.")

    now = _utcnow()
    exp_dt = _parse_optional_expiry(license_expires_at) if license_expires_at is not None else ds_row.license_expires_at
    if license_expires_at is not None and exp_dt is None:
        raise ValueError("Invalid license_expires_at format (expected ISO-8601 date or datetime).")

    if norm_decision == "approve":
        if ds_row.license_status != "verified":
            raise ValueError(
                f"Cannot approve ingestion while dataset license_status='{ds_row.license_status}' (must be 'verified')."
            )
        if not allow_storage:
            raise ValueError("Approving a dataset for ingestion requires allow_storage=True.")
        if exp_dt is not None and exp_dt <= now:
            raise ValueError("Cannot approve a dataset whose licence has already expired.")

    eff_storage = bool(allow_storage) if norm_decision == "approve" else False
    eff_commercial = bool(allow_commercial_use) if norm_decision == "approve" else False

    review_row = DatasetAuthorizationReview(
        dataset_id=ds_row.id,
        reviewer_user_id=reviewer_user_id,
        reviewer_email=reviewer_email[:180],
        decision=norm_decision,
        approved_allow_storage=eff_storage,
        approved_allow_commercial_use=eff_commercial,
        license_status_at_review=ds_row.license_status,
        license_expires_at=exp_dt,
        evidence_reference=ev_clean[:400],
        review_notes=notes_clean,
        reviewed_at=now,
    )
    db.add(review_row)

    meta = dict(ds_row.metadata_json or {}) if isinstance(ds_row.metadata_json, dict) else {}
    if norm_decision == "approve":
        ds_row.authorization_review_status = "approved"
        ds_row.approved_for_ingestion = True
        ds_row.approved_by_user_id = reviewer_user_id
        ds_row.approved_by_email = reviewer_email[:180]
        ds_row.approved_at = now
        ds_row.allow_storage = eff_storage
        ds_row.allow_commercial_use = eff_commercial
        ds_row.license_expires_at = exp_dt
        ds_row.licensing_evidence_summary = ev_clean[:400]
        ds_row.last_verified_at = now
        ds_row.acquisition_status = "approved_for_ingestion"
        meta["allow_storage"] = eff_storage
        meta["allow_commercial_use"] = eff_commercial
        meta["licensing_evidence"] = ev_clean[:400]
        meta["license_expires_at"] = license_expires_at or (exp_dt.isoformat() if exp_dt else None)
        meta["revoked_at"] = None
    elif norm_decision == "reject":
        ds_row.authorization_review_status = "rejected"
        ds_row.approved_for_ingestion = False
        ds_row.approved_by_user_id = None
        ds_row.approved_by_email = None
        ds_row.approved_at = None
        ds_row.allow_storage = False
        ds_row.allow_commercial_use = False
        ds_row.licensing_evidence_summary = f"Rejected ({reviewer_email}): {ev_clean[:300]}"
        ds_row.acquisition_status = "access_restricted"
        meta["allow_storage"] = False
        meta["allow_commercial_use"] = False
    else:  # revoke
        ds_row.authorization_review_status = "revoked"
        ds_row.license_status = "revoked"
        ds_row.approved_for_ingestion = False
        ds_row.allow_storage = False
        ds_row.allow_commercial_use = False
        ds_row.licensing_evidence_summary = f"Revoked ({reviewer_email}): {ev_clean[:300]}"
        ds_row.acquisition_status = "access_restricted"
        meta["allow_storage"] = False
        meta["allow_commercial_use"] = False
        meta["revoked_at"] = now.isoformat()
        meta["revocation_reason"] = notes_clean[:240]

    ds_row.metadata_json = meta
    db.commit()
    db.refresh(ds_row)
    db.refresh(review_row)
    auth_out = get_dataset_authorization_state(ds_row)
    return {
        "review_id": review_row.id,
        "dataset_key": ds_row.dataset_key,
        "decision": norm_decision,
        "reviewer_email": review_row.reviewer_email,
        "reviewed_at": review_row.reviewed_at.isoformat(),
        "authorization_review_status": auth_out["authorization_review_status"],
        "approved_for_ingestion": bool(ds_row.approved_for_ingestion),
        "is_ingestion_permitted": auth_out["permitted"],
        "allow_storage": auth_out["allow_storage"],
        "allow_commercial_use": auth_out["allow_commercial_use"],
        "license_expires_at": auth_out["license_expires_at"],
        "evidence_reference": review_row.evidence_reference,
    }


def list_dataset_authorization_reviews(db: Session, dataset_key: str) -> List[Dict[str, Any]]:
    ds_row = db.query(OfficialDataset).filter(OfficialDataset.dataset_key == dataset_key).first()
    if not ds_row:
        raise ValueError(f"Unknown dataset_key '{dataset_key}'.")
    rows = (
        db.query(DatasetAuthorizationReview)
        .filter(DatasetAuthorizationReview.dataset_id == ds_row.id)
        .order_by(DatasetAuthorizationReview.id.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "decision": r.decision,
            "reviewer_email": r.reviewer_email,
            "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
            "approved_allow_storage": bool(r.approved_allow_storage),
            "approved_allow_commercial_use": bool(r.approved_allow_commercial_use),
            "license_status_at_review": r.license_status_at_review,
            "license_expires_at": r.license_expires_at.isoformat() if r.license_expires_at else None,
            "evidence_reference": r.evidence_reference,
            "review_notes": r.review_notes,
        }
        for r in rows
    ]
