import hashlib
import math
import os
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List

import numpy as np
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.security import hash_password
from backend.app.db.models import (
    Alert,
    City,
    DataQualityResult,
    DataSource,
    District,
    EconomicIndicator,
    InfrastructureProject,
    IngestionRun,
    Locality,
    MarketIndex,
    MarketObservation,
    NewsArticle,
    PropertyListing,
    State,
    Transaction,
    User,
)
from data_engine.connectors.indian_sources import ALL_CONNECTORS
from data_engine.geography.india_geo import INDIA_CITIES, INDIA_LOCALITIES, INDIA_STATES
from data_engine.geography.national_catalog import (
    OFFICIAL_MOHUA_METRO_INFRA,
    OFFICIAL_RBI_HPI_ALL_INDIA,
    VERIFIED_REF_DATE,
)
from data_engine.pipeline.deduplicator import detect_duplicate_listings
from data_engine.pipeline.normalizer import normalize_listing_record
from data_engine.pipeline.validator import validate_listing_record


def _month_start(dt: date, months_back: int) -> date:
    y = dt.year
    m = dt.month - months_back
    while m <= 0:
        m += 12
        y -= 1
    return date(y, m, 1)


def seed_geography_and_sources(db: Session) -> Dict[str, int]:
    """Idempotently seeds India national geographical hierarchy (36 States/UTs, Districts, 73+ Urban Centres),
    verified public reference records (RBI All-India HPI, MoHUA Metros, Census 2011 demographics), and sources."""
    state_map: Dict[str, State] = {}
    new_states = 0
    for s in INDIA_STATES:
        existing = db.query(State).filter(State.code == s["code"]).first()
        if not existing:
            existing = State(
                name=s["name"],
                code=s["code"],
                region=s["region"],
                is_union_territory=bool(s.get("is_ut", False)),
                lgd_code=s.get("lgd_code"),
                census_2011_code=s.get("census_code"),
                capital=s.get("capital"),
                census_2011_population=s.get("pop_2011"),
                source_attribution="LGD (lgdirectory.gov.in) / Census of India 2011",
            )
            db.add(existing)
            db.flush()
            new_states += 1
        else:
            existing.name = s["name"]
            existing.region = s["region"]
            existing.is_union_territory = bool(s.get("is_ut", False))
            existing.lgd_code = s.get("lgd_code")
            existing.census_2011_code = s.get("census_code")
            existing.capital = s.get("capital")
            if s.get("pop_2011") is not None:
                existing.census_2011_population = s.get("pop_2011")
        state_map[s["code"]] = existing

    district_map: Dict[tuple[int, str], District] = {}
    new_districts = 0
    for c in INDIA_CITIES:
        st = state_map[c["state_code"]]
        d_name = c.get("district_name")
        if d_name:
            key = (st.id, d_name)
            dist = district_map.get(key) or db.query(District).filter(District.state_id == st.id, District.name == d_name).first()
            if not dist:
                dist = District(state_id=st.id, name=d_name, headquarters=c["name"])
                db.add(dist)
                db.flush()
                new_districts += 1
            district_map[key] = dist

    city_map: Dict[str, City] = {}
    new_cities = 0
    for c in INDIA_CITIES:
        st = state_map[c["state_code"]]
        if not (6.0 <= c["lat"] <= 37.5 and 68.0 <= c["lon"] <= 98.0):
            raise ValueError(f"Invalid coordinate bounds for Indian city: {c['name']}")
        dist = district_map.get((st.id, c.get("district_name") or "")) if c.get("district_name") else None
        existing = db.query(City).filter(City.state_id == st.id, City.name == c["name"]).first()
        if not existing:
            existing = City(
                state_id=st.id,
                district_id=dist.id if dist else None,
                name=c["name"],
                district_name=c.get("district_name"),
                metropolitan_region=c.get("metropolitan_region"),
                alternative_names=c.get("alternative_names", []),
                urban_classification=c.get("urban_classification"),
                census_population=c.get("census_population"),
                census_population_year=c.get("census_population_year"),
                nhb_residex_covered=bool(c.get("nhb_residex_covered", False)),
                rbi_hpi_covered=bool(c.get("rbi_hpi_covered", False)),
                smart_city=bool(c.get("smart_city", False)),
                region=c["region"],
                city_group=c["city_group"],
                tier=c["tier"],
                latitude=c["lat"],
                longitude=c["lon"],
                is_pilot=c["is_pilot"],
                data_availability_status=c["status"],
                data_coverage_score=c["coverage"],
                real_data_coverage_score=c.get("real_coverage", 0.0),
                forecast_available=c["forecast_available"],
                last_verified_date=VERIFIED_REF_DATE,
                source_attribution="LGD / Census of India 2011 / NHB RESIDEX / MoHUA",
            )
            db.add(existing)
            db.flush()
            new_cities += 1
        else:
            existing.district_id = dist.id if dist else existing.district_id
            existing.district_name = c.get("district_name") or existing.district_name
            existing.metropolitan_region = c.get("metropolitan_region") or existing.metropolitan_region
            existing.alternative_names = c.get("alternative_names") or existing.alternative_names
            existing.urban_classification = c.get("urban_classification") or existing.urban_classification
            if c.get("census_population") is not None:
                existing.census_population = c["census_population"]
                existing.census_population_year = c.get("census_population_year")
            existing.nhb_residex_covered = bool(c.get("nhb_residex_covered", existing.nhb_residex_covered))
            existing.rbi_hpi_covered = bool(c.get("rbi_hpi_covered", existing.rbi_hpi_covered))
            existing.smart_city = bool(c.get("smart_city", existing.smart_city))
            existing.region = c["region"]
            existing.city_group = c["city_group"]
            existing.tier = c["tier"]
            existing.is_pilot = c["is_pilot"]
            if existing.data_availability_status != "verified_data_available":
                existing.data_availability_status = c["status"]
                existing.data_coverage_score = c["coverage"]
            existing.forecast_available = c["forecast_available"]
            existing.last_verified_date = VERIFIED_REF_DATE
            verified_cnt = (
                db.query(func.count(MarketObservation.id))
                .filter(MarketObservation.city_id == existing.id, MarketObservation.is_synthetic.is_(False))
                .scalar()
                or 0
            )
            existing.real_data_coverage_score = min(1.0, verified_cnt / 40.0) if verified_cnt > 0 else 0.0
            last_ts = (
                db.query(func.max(MarketObservation.collection_timestamp))
                .filter(MarketObservation.city_id == existing.id)
                .scalar()
            )
            if last_ts is not None:
                existing.last_data_update_at = last_ts
        city_map[c["name"]] = existing

    loc_count = 0
    for loc in INDIA_LOCALITIES:
        city = city_map[loc["city"]]
        existing = db.query(Locality).filter(Locality.city_id == city.id, Locality.name == loc["name"]).first()
        if not existing and loc.get("pin"):
            # Safely rehome previously misplaced seed locality (e.g., Thane West 400601 moved from Mumbai -> Thane)
            misplaced = (
                db.query(Locality)
                .filter(Locality.name == loc["name"], Locality.pin_code == loc["pin"])
                .first()
            )
            if misplaced is not None:
                misplaced.city_id = city.id
                misplaced.zone = loc["zone"]
                existing = misplaced
        if not existing:
            existing = Locality(
                city_id=city.id,
                name=loc["name"],
                pin_code=loc["pin"],
                zone=loc["zone"],
                latitude=loc["lat"],
                longitude=loc["lon"],
                geom_wkt=f"POINT({loc['lon']} {loc['lat']})",
                data_availability_status=loc["status"],
                data_coverage_score=loc["coverage"],
                median_price_sqft_inr=float(loc["base_psf"]),
            )
            db.add(existing)
            loc_count += 1
        else:
            existing.data_availability_status = loc["status"]
            existing.data_coverage_score = loc["coverage"]
            last_loc_ts = (
                db.query(func.max(MarketObservation.collection_timestamp))
                .filter(MarketObservation.locality_id == existing.id)
                .scalar()
            )
            if last_loc_ts is not None:
                existing.last_data_update_at = last_loc_ts

    # Register honest external connectors
    now = datetime.now(timezone.utc)
    cadence_map = {
        "rbi_dbie": (720, "adapter_pending", "Reserve Bank of India (DBIE) Statistical Portal"),
        "nhb_residex": (720, "adapter_pending", "National Housing Bank (NHB) RESIDEX"),
        "up_rera": (168, "adapter_pending", "Uttar Pradesh Real Estate Regulatory Authority (UP RERA)"),
        "mospi": (720, "adapter_pending", "Ministry of Statistics & Programme Implementation (MOSPI)"),
        "data_gov_in": (24, "unverified", "Open Government Data Platform India (data.gov.in)"),
        "licensed_listings_api": (24, "unverified", "Commercial Licensed Real Estate Listings Partner API"),
        "india_real_estate_rss": (6, "rss_syndicated", "Economic Times / LiveMint Syndicated RSS Feeds"),
    }
    for conn in ALL_CONNECTORS:
        health = conn.check_health()
        cadence_h, ver_status, attrib = cadence_map.get(conn.slug, (24, "unverified", conn.name))
        ds = db.query(DataSource).filter(DataSource.slug == conn.slug).first()
        if not ds:
            ds = DataSource(
                name=conn.name,
                slug=conn.slug,
                category=conn.category,
                base_url=conn.base_url,
                connector_type="external_api_or_adapter",
                connection_status=health.connection_status,
                verification_status=ver_status,
                expected_cadence_hours=cadence_h,
                source_attribution=attrib,
                auth_required=conn.auth_required,
                is_configured=health.connection_status in {"connected", "configured_ready"},
                robots_respected=True,
                license_notes=conn.license_notes,
                last_checked_at=now,
                last_error=health.error_message,
            )
            db.add(ds)
        else:
            if ds.verification_status == "unverified" and ver_status != "unverified":
                ds.verification_status = ver_status
            ds.expected_cadence_hours = cadence_h
            if not ds.source_attribution:
                ds.source_attribution = attrib

    # Register clearly labeled synthetic demonstration source
    demo_src = db.query(DataSource).filter(DataSource.slug == "synthetic_demo_engine").first()
    if not demo_src:
        demo_src = DataSource(
            name="PROPHECY Synthetic Demonstration Generator",
            slug="synthetic_demo_engine",
            category="synthetic_demonstration",
            base_url="internal://synthetic-demo",
            connector_type="synthetic_generator",
            connection_status="demonstration_mode",
            verification_status="synthetic_baseline",
            expected_cadence_hours=24,
            source_attribution="PROPHECY Internal Synthetic Demonstration Generator (non-live test data)",
            auth_required=False,
            is_configured=True,
            robots_respected=True,
            license_notes=(
                "Generates strictly labeled synthetic demonstration data (is_synthetic=True) for Delhi NCR pilot "
                "testing and UI validation when commercial/official real-time feeds are not connected."
            ),
            last_checked_at=now,
            last_success_at=now,
        )
        db.add(demo_src)
    else:
        demo_src.verification_status = "synthetic_baseline"
        if not demo_src.source_attribution:
            demo_src.source_attribution = "PROPHECY Internal Synthetic Demonstration Generator (non-live test data)"

    # Seed initial users (admin, analyst, viewer) safely:
    # In production/staging, refuse hardcoded dev passwords and require explicit strong env overrides.
    if db.query(User).count() == 0:
        runtime_settings = get_settings()
        is_prod = runtime_settings.is_production_like
        dev_defaults = {
            "admin": "ProphecyAdmin!2026",
            "analyst": "ProphecyAnalyst!2026",
            "viewer": "ProphecyViewer!2026",
        }
        seed_specs = [
            ("admin@prophecy.ai", "Prophecy Platform Admin", "admin", "DEMO_ADMIN_PASSWORD"),
            ("analyst@prophecy.ai", "NCR Market Analyst", "analyst", "DEMO_ANALYST_PASSWORD"),
            ("viewer@prophecy.ai", "Read-Only Reviewer", "viewer", "DEMO_VIEWER_PASSWORD"),
        ]
        users_to_add = []
        for email_addr, full_name, role_name, env_var in seed_specs:
            env_pwd = (os.getenv(env_var) or "").strip()
            if is_prod:
                if not env_pwd or len(env_pwd) < 12 or env_pwd == dev_defaults[role_name]:
                    continue
                chosen_pwd = env_pwd
            else:
                chosen_pwd = env_pwd or dev_defaults[role_name]
            users_to_add.append(
                User(
                    email=email_addr,
                    full_name=full_name,
                    hashed_password=hash_password(chosen_pwd),
                    role=role_name,
                )
            )
        if users_to_add:
            db.add_all(users_to_add)

    # Import verified official RBI All-India HPI (Base 2022-23=100) & MoHUA Metro Reference Networks (is_synthetic=False)
    rbi_src = db.query(DataSource).filter(DataSource.slug == "rbi_dbie").first()
    if rbi_src:
        for h in OFFICIAL_RBI_HPI_ALL_INDIA:
            exists_idx = (
                db.query(MarketIndex)
                .filter(
                    MarketIndex.index_series == "RBI_HPI_ALL_INDIA_2022_23",
                    MarketIndex.period_date == h["period_date"],
                )
                .first()
            )
            if not exists_idx:
                db.add(
                    MarketIndex(
                        source_id=rbi_src.id,
                        city_id=None,
                        index_name="RBI Official All-India House Price Index",
                        index_series="RBI_HPI_ALL_INDIA_2022_23",
                        period_date=h["period_date"],
                        index_value=float(h["index_value"]),
                        base_period="FY 2022-23 = 100",
                        yoy_change_pct=float(h["yoy_change_pct"]),
                        validation_status="validated",
                        is_synthetic=False,
                        data_origin="official_rbi_press_release",
                        raw_payload_json={"quarter": h["quarter"], "source": "RBI DBIE / Quarterly HPI Release"},
                    )
                )

    for metro in OFFICIAL_MOHUA_METRO_INFRA:
        target_city = city_map.get(metro["city"])
        if not target_city:
            continue
        exists_inf = (
            db.query(InfrastructureProject)
            .filter(
                InfrastructureProject.city_id == target_city.id,
                InfrastructureProject.name == metro["name"],
            )
            .first()
        )
        if not exists_inf and rbi_src:
            db.add(
                InfrastructureProject(
                    city_id=target_city.id,
                    locality_id=None,
                    source_id=rbi_src.id,
                    name=metro["name"],
                    category=metro["category"],
                    status=metro["status"],
                    corridor_or_line=metro["corridor"],
                    impact_radius_km=5.0,
                    latitude=metro["lat"],
                    longitude=metro["lon"],
                    source_url=metro["url"],
                    verification_status="verified_public_authority",
                    is_synthetic=False,
                    data_origin="official_mohua_public_reference",
                )
            )

    db.commit()
    return {
        "states": len(state_map),
        "new_states": new_states,
        "districts": len(district_map),
        "new_districts": new_districts,
        "cities": len(city_map),
        "new_cities": new_cities,
        "new_localities": loc_count,
    }


def seed_synthetic_demo_data(db: Session) -> Dict[str, int]:
    """
    Populates clearly labeled synthetic demonstration records (is_synthetic=True,
    data_origin='synthetic_demo') for Delhi NCR pilot testing. Never claims to be live data.
    """
    settings = get_settings()
    if not settings.ALLOW_SYNTHETIC_DEMO_DATA:
        return {"skipped": 1}

    if db.query(MarketObservation).count() > 0:
        return {"already_seeded": 1}

    demo_src = db.query(DataSource).filter(DataSource.slug == "synthetic_demo_engine").first()
    if not demo_src:
        seed_geography_and_sources(db)
        demo_src = db.query(DataSource).filter(DataSource.slug == "synthetic_demo_engine").first()

    rng = np.random.default_rng(42)
    today = date.today()
    now = datetime.now(timezone.utc)

    run = IngestionRun(
        source_id=demo_src.id,
        status="completed",
        started_at=now,
        completed_at=now,
        metadata_json={"mode": "synthetic_demo_seed", "pilot_region": "Delhi NCR"},
    )
    db.add(run)
    db.flush()

    localities = db.query(Locality).all()
    loc_by_name = {loc.name: loc for loc in localities}
    cities = {c.name: c for c in db.query(City).all()}
    meta_by_name = {m["name"]: m for m in INDIA_LOCALITIES}

    obs_count = 0
    # 1. Historical monthly MarketObservations (42 months for pilot NCR, 8 months for expansion cities)
    for loc in localities:
        meta = meta_by_name.get(loc.name)
        if not meta:
            continue
        city = db.query(City).filter(City.id == loc.city_id).first()
        n_months = 42 if (city and city.is_pilot) else 8
        base_psf = float(meta["base_psf"])
        ann_growth = float(meta["growth_ann"])
        monthly_g = (1.0 + ann_growth) ** (1.0 / 12.0) - 1.0

        for cat in ["apartment", "builder_floor"]:
            cat_mult = 1.0 if cat == "apartment" else 1.08
            ask_series: List[float] = []
            reg_series: List[float] = []
            for m_back in range(n_months - 1, -1, -1):
                p_date = _month_start(today, m_back)
                # Back-project from current base_psf
                trend_factor = (1.0 + monthly_g) ** (-m_back)
                seasonal = 1.0 + 0.014 * math.sin(2.0 * math.pi * p_date.month / 12.0)
                noise = float(rng.normal(0.0, 0.012))
                # Intentional notable shift in Sector 150 last 2 months for anomaly detection demo
                spike = 1.14 if (loc.name == "Sector 150" and m_back <= 1 and cat == "apartment") else 1.0

                ask_med = round(base_psf * cat_mult * trend_factor * seasonal * (1.0 + noise) * spike, 2)
                reg_med = round(ask_med * float(rng.uniform(0.89, 0.94)), 2)
                ask_series.append(ask_med)
                reg_series.append(reg_med)

                yoy_ask = round(((ask_med / ask_series[-13]) - 1.0) * 100.0, 2) if len(ask_series) >= 13 else None
                qoq_ask = round(((ask_med / ask_series[-4]) - 1.0) * 100.0, 2) if len(ask_series) >= 4 else None
                yoy_reg = round(((reg_med / reg_series[-13]) - 1.0) * 100.0, 2) if len(reg_series) >= 13 else None
                qoq_reg = round(((reg_med / reg_series[-4]) - 1.0) * 100.0, 2) if len(reg_series) >= 4 else None

                l_cnt = int(rng.integers(18, 65)) if (city and city.is_pilot) else int(rng.integers(2, 7))
                t_cnt = int(rng.integers(8, 30)) if (city and city.is_pilot) else int(rng.integers(1, 4))

                db.add(
                    MarketObservation(
                        locality_id=loc.id,
                        city_id=loc.city_id,
                        source_id=demo_src.id,
                        property_category=cat,
                        observation_type="asking_price",
                        period_date=p_date,
                        median_price_sqft_inr=ask_med,
                        p25_price_sqft_inr=round(ask_med * 0.88, 2),
                        p75_price_sqft_inr=round(ask_med * 1.14, 2),
                        listing_count=l_cnt,
                        transaction_count=0,
                        yoy_change_pct=yoy_ask,
                        qoq_change_pct=qoq_ask,
                        validation_status="validated",
                        is_synthetic=True,
                        data_origin="synthetic_demo",
                    )
                )
                db.add(
                    MarketObservation(
                        locality_id=loc.id,
                        city_id=loc.city_id,
                        source_id=demo_src.id,
                        property_category=cat,
                        observation_type="registered_transaction",
                        period_date=p_date,
                        median_price_sqft_inr=reg_med,
                        p25_price_sqft_inr=round(reg_med * 0.90, 2),
                        p75_price_sqft_inr=round(reg_med * 1.11, 2),
                        listing_count=0,
                        transaction_count=t_cnt,
                        yoy_change_pct=yoy_reg,
                        qoq_change_pct=qoq_reg,
                        validation_status="validated",
                        is_synthetic=True,
                        data_origin="synthetic_demo",
                    )
                )
                obs_count += 2

    # 2. Synthetic reference city indices (strictly labeled synthetic_demo)
    for cname, city in cities.items():
        if not city.is_pilot:
            continue
        base_idx = 112.0
        for q_back in range(13, -1, -1):
            p_date = _month_start(today, q_back * 3)
            val = round(base_idx * ((1.022) ** (13 - q_back)) + float(rng.normal(0, 0.8)), 2)
            yoy = round(((val / (base_idx * ((1.022) ** max(0, 13 - q_back - 4)))) - 1.0) * 100.0, 2) if q_back <= 9 else None
            db.add(
                MarketIndex(
                    source_id=demo_src.id,
                    city_id=city.id,
                    index_name="PROPHECY Synthetic Reference HPI (Demo)",
                    index_series=f"SYNTH-HPI-{cname.upper().replace(' ', '_')}",
                    period_date=p_date,
                    index_value=val,
                    base_period="2022-Q1 = 100 (Synthetic Demo)",
                    yoy_change_pct=yoy,
                    validation_status="validated",
                    verification_status="synthetic_baseline",
                    is_synthetic=True,
                    data_origin="synthetic_demo",
                )
            )

    # 3. Property listings & transactions run through Normalization -> Validation -> Deduplication
    raw_listings: List[Dict] = []
    cities_by_id = {c.id: c for c in cities.values()}
    pilot_locs = [
        loc
        for loc in localities
        if loc.city_id in cities_by_id
        and cities_by_id[loc.city_id].is_pilot
        and meta_by_name.get(loc.name, {}).get("status") in {"synthetic_demo", "demonstration_data_only"}
    ]

    prop_types = ["apartment", "builder_floor", "independent_house", "villa"]
    conditions = ["new", "good", "resale_fair"]

    for i in range(950):
        loc = pilot_locs[i % len(pilot_locs)]
        meta = meta_by_name[loc.name]
        ptype = prop_types[int(rng.choice([0, 0, 0, 1, 1, 2, 3]))]
        bhk = int(rng.choice([2, 3, 3, 4])) if ptype != "villa" else int(rng.choice([4, 5]))
        built_up = round(float(bhk * 480 + rng.normal(180, 95)), 0)
        built_up = max(650.0, built_up)
        carpet = round(built_up * float(rng.uniform(0.70, 0.80)), 0)
        age = round(float(rng.uniform(0.0, 16.0)), 1)
        total_floors = int(rng.choice([4, 12, 18, 24, 30])) if ptype == "apartment" else int(rng.choice([2, 3, 4]))
        floor_no = int(rng.integers(1, total_floors + 1))
        parking = bool(rng.choice([True, True, True, False]))
        cond = str(rng.choice(conditions))
        days_ago = int(rng.integers(1, 540))
        ev_ts = now - timedelta(days=days_ago)

        # Price determinants so ML models learn realistic India NCR structural pricing
        base_psf = float(meta["base_psf"])
        ptype_mult = {"apartment": 1.0, "builder_floor": 1.08, "independent_house": 1.22, "villa": 1.32}[ptype]
        age_factor = max(0.72, 1.0 - 0.012 * age)
        floor_factor = 1.0 + (0.004 * min(floor_no, 15))
        parking_factor = 1.04 if parking else 0.96
        cond_factor = {"new": 1.08, "good": 1.0, "resale_fair": 0.91}[cond]
        time_trend = (1.0 + float(meta["growth_ann"])) ** (-days_ago / 365.0)
        noise = float(rng.normal(1.0, 0.045))

        ppsf = base_psf * ptype_mult * age_factor * floor_factor * parking_factor * cond_factor * time_trend * noise
        asking_price = round(ppsf * built_up, 2)

        raw_listings.append(
            {
                "locality_id": loc.id,
                "source_id": demo_src.id,
                "source_record_id": f"DEMO-LST-{i+1:05d}",
                "property_type": ptype,
                "title": f"{bhk} BHK {ptype.replace('_', ' ').title()} in {loc.name}",
                "asking_price_inr": asking_price,
                "built_up_area": built_up,
                "carpet_area": carpet,
                "area_unit": "sqft",
                "bedrooms": bhk,
                "bathrooms": max(1, bhk - (0 if bhk <= 3 else 1)),
                "property_age_years": age,
                "floor_number": floor_no,
                "total_floors": total_floors,
                "parking_available": parking,
                "amenities_json": {
                    "clubhouse": ptype == "apartment",
                    "power_backup": True,
                    "lift": total_floors > 4,
                    "metro_proximity_km": round(float(rng.uniform(0.4, 5.5)), 1),
                },
                "condition": cond,
                "event_timestamp": ev_ts,
                "publication_timestamp": ev_ts,
                "is_synthetic": True,
                "data_origin": "synthetic_demo",
            }
        )

    # Inject 8 intentionally bad records & 6 near-duplicates to test quarantine & dedup pipeline
    sample_loc = pilot_locs[0]
    raw_listings.extend(
        [
            {
                "locality_id": sample_loc.id,
                "source_id": demo_src.id,
                "source_record_id": "DEMO-BAD-001",
                "property_type": "apartment",
                "title": "Corrupt Zero Price Listing",
                "asking_price_inr": 0,
                "built_up_area": 1400,
                "area_unit": "sqft",
                "bedrooms": 3,
                "bathrooms": 2,
                "event_timestamp": now,
                "is_synthetic": True,
                "data_origin": "synthetic_demo",
            },
            {
                "locality_id": sample_loc.id,
                "source_id": demo_src.id,
                "source_record_id": "DEMO-BAD-002",
                "property_type": "apartment",
                "title": "Carpet Exceeds Built-up Anomaly",
                "asking_price_inr": 14000000,
                "built_up_area": 1100,
                "carpet_area": 1450,
                "area_unit": "sqft",
                "bedrooms": 2,
                "bathrooms": 2,
                "event_timestamp": now,
                "is_synthetic": True,
                "data_origin": "synthetic_demo",
            },
            {
                "locality_id": sample_loc.id,
                "source_id": demo_src.id,
                "source_record_id": "DEMO-OUTLIER-003",
                "property_type": "apartment",
                "title": "Extreme Outlier Price Listing",
                "asking_price_inr": 650000000,
                "built_up_area": 1200,
                "area_unit": "sqft",
                "bedrooms": 3,
                "bathrooms": 3,
                "event_timestamp": now,
                "is_synthetic": True,
                "data_origin": "synthetic_demo",
            },
        ]
    )
    # Add 5 duplicate copies of listing 0-4
    for j in range(5):
        dup = dict(raw_listings[j])
        dup["source_record_id"] = f"DEMO-DUP-{j+1:03d}"
        dup["asking_price_inr"] = round(dup["asking_price_inr"] * 1.005, 2)
        raw_listings.append(dup)

    normalized_list = [normalize_listing_record(r) for r in raw_listings]
    known_loc_ids = {l.id for l in localities}
    valid_records = []
    quarantined_count = 0

    for rec in normalized_list:
        outcome = validate_listing_record(rec, known_locality_ids=known_loc_ids)
        if not outcome.is_valid:
            quarantined_count += 1
            for issue in outcome.issues:
                db.add(
                    DataQualityResult(
                        ingestion_run_id=run.id,
                        source_id=demo_src.id,
                        entity_type="property_listing",
                        record_ref=rec.get("source_record_id"),
                        check_name=issue.check_name,
                        status="quarantined",
                        severity=issue.severity,
                        details=issue.details,
                        raw_payload_json={"title": rec.get("title"), "price": rec.get("asking_price_inr")},
                    )
                )
            continue
        rec["validation_status"] = outcome.status
        rec["quality_score"] = outcome.quality_score
        rec["is_stale"] = outcome.is_stale
        valid_records.append(rec)

    unique_records, duplicate_records = detect_duplicate_listings(valid_records)
    for rec in unique_records + duplicate_records:
        db.add(
            PropertyListing(
                locality_id=rec["locality_id"],
                source_id=rec["source_id"],
                source_record_id=rec.get("source_record_id"),
                record_hash=rec["record_hash"],
                property_type=rec["property_type"],
                title=rec["title"],
                asking_price_inr=rec["asking_price_inr"],
                built_up_area_sqft=rec["built_up_area_sqft"],
                carpet_area_sqft=rec.get("carpet_area_sqft"),
                price_per_sqft_inr=rec["price_per_sqft_inr"],
                bedrooms=rec["bedrooms"],
                bathrooms=rec["bathrooms"],
                property_age_years=rec.get("property_age_years", 0.0),
                floor_number=rec.get("floor_number", 1),
                total_floors=rec.get("total_floors", 4),
                parking_available=rec.get("parking_available", True),
                amenities_json=rec.get("amenities_json", {}),
                condition=rec.get("condition", "good"),
                event_timestamp=rec["event_timestamp"],
                publication_timestamp=rec.get("publication_timestamp"),
                validation_status=rec["validation_status"],
                quality_score=rec["quality_score"],
                is_duplicate=rec["is_duplicate"],
                is_stale=rec["is_stale"],
                is_synthetic=True,
                data_origin="synthetic_demo",
            )
        )

    # 4. Registered Transactions (separate table from asking listings)
    txn_count = 0
    for idx, rec in enumerate(unique_records[:450]):
        reg_discount = float(rng.uniform(0.88, 0.95))
        reg_price = round(rec["asking_price_inr"] * reg_discount, 2)
        reg_ppsf = round(reg_price / rec["built_up_area_sqft"], 2)
        reg_date = (rec["event_timestamp"] - timedelta(days=int(rng.integers(5, 30)))).date()
        db.add(
            Transaction(
                locality_id=rec["locality_id"],
                source_id=demo_src.id,
                source_record_id=f"DEMO-TXN-{idx+1:05d}",
                record_hash=hashlib.sha256(f"txn-{rec['record_hash']}".encode()).hexdigest(),
                property_type=rec["property_type"],
                registered_price_inr=reg_price,
                built_up_area_sqft=rec["built_up_area_sqft"],
                carpet_area_sqft=rec.get("carpet_area_sqft"),
                price_per_sqft_inr=reg_ppsf,
                registration_date=reg_date,
                validation_status="validated",
                quality_score=1.0,
                is_synthetic=True,
                data_origin="synthetic_demo",
            )
        )
        txn_count += 1

    run.records_fetched = len(raw_listings)
    run.records_accepted = len(unique_records)
    run.records_quarantined = quarantined_count
    run.records_deduplicated = len(duplicate_records)

    # 5. Curated Infrastructure Reference Projects (public reference catalog)
    infra_catalog = [
        ("Noida", "Sector 150", "Noida International Airport (Jewar) Expressway Link", "airport_connectivity", "under_construction", "Yamuna Expressway", 2026, 29560.0, 15.0, 28.4368, 77.4847, "https://www.up-rera.in/"),
        ("Gurugram", "Sector 82 (New Gurugram)", "Dwarka Expressway (NH-248BB)", "expressway", "partially_operational", "NH-248BB Corridor", 2025, 9000.0, 6.0, 28.4250, 76.9850, "https://nhai.gov.in/"),
        ("Ghaziabad", "Raj Nagar Extension", "Delhi-Ghaziabad-Meerut RRTS (Namo Bharat)", "rapid_rail", "operational_phase", "RRTS Corridor", 2025, 30274.0, 5.0, 28.6980, 77.4410, "https://ncrtc.in/"),
        ("Delhi", "Dwarka", "Delhi Metro Phase IV & Urban Extension Road-II (UER-II)", "metro_highway", "under_construction", "UER-II / Metro", 2025, 7716.0, 5.0, 28.5921, 77.0460, "https://www.delhimetrorail.com/"),
        ("Greater Noida", "Techzone IV (Noida Ext)", "Noida Metro Aqua Line Extension (Sector 51 to Knowledge Park V)", "metro", "approved", "Aqua Line Ext", 2028, 2991.0, 4.0, 28.5960, 77.4414, "https://www.nmrcnoida.com/"),
        ("Gurugram", "Sohna Road", "Gurugram Metro Millennium City Centre - Cyber City Loop", "metro", "approved", "HUDA City Centre Loop", 2028, 5452.0, 4.0, 28.4250, 77.0390, "https://hmrl.co.in/"),
    ]
    for cname, lname, proj_name, cat, status, corr, comp_yr, budget, radius, lat, lon, url in infra_catalog:
        c = cities.get(cname)
        l = loc_by_name.get(lname)
        if c:
            db.add(
                InfrastructureProject(
                    city_id=c.id,
                    locality_id=l.id if l else None,
                    source_id=demo_src.id,
                    name=proj_name,
                    category=cat,
                    status=status,
                    corridor_or_line=corr,
                    expected_completion_year=comp_yr,
                    estimated_budget_cr=budget,
                    impact_radius_km=radius,
                    latitude=lat,
                    longitude=lon,
                    source_url=url,
                    verification_status="public_reference_requires_live_check",
                    is_synthetic=False,
                    data_origin="curated_public_reference",
                )
            )

    # 6. Synthetic Macro Indicators (clearly labeled synthetic_demo)
    for m_back in range(12, -1, -1):
        p_date = _month_start(today, m_back)
        db.add(
            EconomicIndicator(
                source_id=demo_src.id,
                indicator_name="RBI Policy Repo Rate (Reference Demo Series)",
                indicator_code="DEMO_REPO_RATE",
                geography="India",
                period_date=p_date,
                value=6.50 if m_back > 2 else 6.25,
                unit="%",
                verification_status="synthetic_baseline",
                is_synthetic=True,
                data_origin="synthetic_demo",
            )
        )
        db.add(
            EconomicIndicator(
                source_id=demo_src.id,
                indicator_name="CPI Housing Index YoY (Reference Demo Series)",
                indicator_code="DEMO_CPI_HOUSING",
                geography="India Urban",
                period_date=p_date,
                value=round(3.1 + 0.15 * math.sin(m_back / 2.0), 2),
                unit="% YoY",
                verification_status="synthetic_baseline",
                is_synthetic=True,
                data_origin="synthetic_demo",
            )
        )

    # 7. Seed a default alert rule for monitoring demo
    analyst = db.query(User).filter(User.email == "analyst@prophecy.ai").first()
    sec150 = loc_by_name.get("Sector 150")
    if analyst and sec150:
        db.add(
            Alert(
                user_id=analyst.id,
                city_id=sec150.city_id,
                locality_id=sec150.id,
                name="Sector 150 Asking Price QoQ Spike > 8%",
                alert_type="price_movement",
                condition_metric="qoq_change_pct",
                condition_operator=">",
                threshold_value=8.0,
                is_active=True,
            )
        )

    # 8. Seed transparent demo-note news item (never disguised as live news)
    rss_src = db.query(DataSource).filter(DataSource.slug == "india_real_estate_rss").first()
    db.add(
        NewsArticle(
            source_id=rss_src.id if rss_src else demo_src.id,
            headline="Live RSS ingestion is configured — run manual or scheduled sync to pull current Indian real-estate headlines",
            summary=(
                "External RSS connectors respect robots.txt and sanitize retrieved content. "
                "When running offline without internet access, no fabricated news articles are generated."
            ),
            original_source="PROPHECY System Notice",
            published_at=now,
            retrieved_at=now,
            location="India",
            category="system_notice",
            source_url="https://data.gov.in/",
            verification_status="system_notice",
            is_synthetic=False,
            data_origin="system_notice",
            content_hash=hashlib.sha256(b"prophecy-system-rss-notice").hexdigest(),
        )
    )

    # Update freshness timestamps on cities and localities that actually received observations
    for loc in localities:
        if loc.name in meta_by_name:
            loc.last_data_update_at = now
    for city in cities.values():
        if city.data_availability_status in {"demonstration_data_only", "partial_data_available", "verified_data_available"}:
            city.last_data_update_at = now

    db.commit()
    return {
        "market_observations": obs_count,
        "listings_accepted": len(unique_records),
        "listings_quarantined": quarantined_count,
        "listings_duplicates": len(duplicate_records),
        "transactions": txn_count,
    }
