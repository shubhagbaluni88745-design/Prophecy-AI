"""
Idempotent India-Wide National Geographic & Public Reference Importer + Exporter.
Exports machine-readable CSV/JSON datasets, data dictionary, source manifest,
and missing-data gap report to data/national/ without ever mixing synthetic
demonstration series into verified public-reference exports.
"""

import csv
import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from backend.app.db.models import (
    City,
    DataSource,
    District,
    EconomicIndicator,
    InfrastructureProject,
    IngestionRun,
    Locality,
    MarketIndex,
    State,
)
from data_engine.geography.inventory import build_location_inventory, export_missing_data_csv
from data_engine.geography.national_catalog import INDIA_STATES_AND_UTS, VERIFIED_REF_DATE
from data_engine.pipeline.demo_generator import seed_geography_and_sources


def seed_census_indicators(db: Session) -> int:
    """
    Idempotently seed Census of India 2011 state/UT population figures as verified
    demographic reference indicators (period_date=2011-03-01, is_synthetic=False).
    States/UTs reorganized post-2011 (Telangana, Ladakh, AP) remain NULL rather than estimated.
    """
    census_src = db.query(DataSource).filter(DataSource.slug == "rbi_dbie").first()
    if not census_src:
        census_src = db.query(DataSource).first()
    if not census_src:
        return 0

    inserted = 0
    census_date = date(2011, 3, 1)
    for s_meta in INDIA_STATES_AND_UTS:
        pop = s_meta.get("pop_2011")
        if pop is None:
            continue
        code = s_meta["code"]
        indicator_code = f"CENSUS_2011_POP_{code}"
        exists = (
            db.query(EconomicIndicator)
            .filter(
                EconomicIndicator.indicator_code == indicator_code,
                EconomicIndicator.period_date == census_date,
            )
            .first()
        )
        if not exists:
            db.add(
                EconomicIndicator(
                    source_id=census_src.id,
                    indicator_name=f"Census 2011 Population — {s_meta['name']}",
                    indicator_code=indicator_code,
                    geography=s_meta["name"],
                    period_date=census_date,
                    value=float(pop),
                    unit="persons",
                    is_synthetic=False,
                    data_origin="census_of_india_2011",
                )
            )
            inserted += 1
    db.flush()
    return inserted


def run_national_import(db: Session) -> Dict[str, Any]:
    """
    Execute idempotent national geographic + verified reference data import and
    log an auditable IngestionRun entry. Preserves all existing verified/pilot records.
    """
    started_at = datetime.now(timezone.utc)
    seed_geography_and_sources(db)
    census_added = seed_census_indicators(db)

    rbi_src = db.query(DataSource).filter(DataSource.slug == "rbi_dbie").first()
    states_cnt = db.query(State).count()
    districts_cnt = db.query(District).count()
    cities_cnt = db.query(City).count()
    locs_cnt = db.query(Locality).count()
    rbi_cnt = db.query(MarketIndex).filter(MarketIndex.is_synthetic.is_(False)).count()
    metro_cnt = db.query(InfrastructureProject).filter(InfrastructureProject.is_synthetic.is_(False)).count()
    census_cnt = db.query(EconomicIndicator).filter(EconomicIndicator.data_origin == "census_of_india_2011").count()

    if rbi_src:
        db.add(
            IngestionRun(
                source_id=rbi_src.id,
                status="success",
                started_at=started_at,
                completed_at=datetime.now(timezone.utc),
                records_fetched=states_cnt + districts_cnt + cities_cnt + rbi_cnt + metro_cnt + census_cnt,
                records_accepted=states_cnt + districts_cnt + cities_cnt + rbi_cnt + metro_cnt + census_cnt,
                records_quarantined=0,
                records_deduplicated=0,
                metadata_json={
                    "programme": "india_wide_national_expansion",
                    "states_uts": states_cnt,
                    "districts": districts_cnt,
                    "cities": cities_cnt,
                    "localities": locs_cnt,
                    "rbi_hpi_points": rbi_cnt,
                    "mohua_metro_projects": metro_cnt,
                    "census_2011_state_indicators": census_cnt,
                    "census_newly_inserted": census_added,
                },
            )
        )
    db.commit()

    return {
        "states_uts": states_cnt,
        "districts": districts_cnt,
        "cities": cities_cnt,
        "localities": locs_cnt,
        "rbi_hpi_points": rbi_cnt,
        "mohua_metro_projects": metro_cnt,
        "census_2011_state_indicators": census_cnt,
    }


def _write_csv_and_json(out_dir: Path, stem: str, rows: List[Dict[str, Any]]) -> Dict[str, str]:
    json_path = out_dir / f"{stem}.json"
    csv_path = out_dir / f"{stem}.csv"
    json_path.write_text(json.dumps(rows, indent=2, default=str), encoding="utf-8")
    if rows:
        fieldnames = list(rows[0].keys())
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            for r in rows:
                flat = {k: (json.dumps(v) if isinstance(v, (list, dict)) else v) for k, v in r.items()}
                writer.writerow(flat)
    else:
        csv_path.write_text("", encoding="utf-8")
    return {"csv": str(csv_path), "json": str(json_path)}


def export_national_datasets(db: Session, output_dir: str = "data/national") -> Dict[str, Any]:
    """
    Export clean, separated machine-readable CSV & JSON files, plus data_dictionary.json,
    source_manifest.json, location_inventory.json, and missing_data_report.csv.
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    exported_at = datetime.now(timezone.utc).isoformat()

    states = db.query(State).order_by(State.name.asc()).all()
    state_by_id = {s.id: s for s in states}
    states_rows = [
        {
            "id": s.id,
            "name": s.name,
            "code": s.code,
            "region": s.region,
            "is_union_territory": bool(s.is_union_territory),
            "lgd_code": s.lgd_code,
            "census_2011_code": s.census_2011_code,
            "capital": s.capital,
            "census_2011_population": s.census_2011_population,
            "census_population_year": 2011 if s.census_2011_population is not None else None,
            "source_attribution": s.source_attribution,
        }
        for s in states
    ]

    districts = db.query(District).order_by(District.state_id.asc(), District.name.asc()).all()
    districts_rows = [
        {
            "id": d.id,
            "state_id": d.state_id,
            "state_name": state_by_id[d.state_id].name if d.state_id in state_by_id else None,
            "state_code": state_by_id[d.state_id].code if d.state_id in state_by_id else None,
            "name": d.name,
            "lgd_code": d.lgd_code,
            "census_2011_code": d.census_2011_code,
            "headquarters": d.headquarters,
            "created_at": d.created_at.isoformat() if d.created_at else None,
        }
        for d in districts
    ]

    cities = db.query(City).order_by(City.name.asc()).all()
    city_by_id = {c.id: c for c in cities}
    cities_rows = [
        {
            "id": c.id,
            "state_id": c.state_id,
            "state_name": state_by_id[c.state_id].name if c.state_id in state_by_id else None,
            "state_code": state_by_id[c.state_id].code if c.state_id in state_by_id else None,
            "region": state_by_id[c.state_id].region if c.state_id in state_by_id else None,
            "is_union_territory": bool(state_by_id[c.state_id].is_union_territory) if c.state_id in state_by_id else False,
            "district_id": c.district_id,
            "district_name": c.district_name,
            "name": c.name,
            "alternative_names": c.alternative_names or [],
            "metropolitan_region": c.metropolitan_region,
            "urban_classification": c.urban_classification,
            "city_group": c.city_group,
            "tier": c.tier,
            "latitude": c.latitude,
            "longitude": c.longitude,
            "census_population": c.census_population,
            "census_population_year": c.census_population_year,
            "nhb_residex_covered": bool(c.nhb_residex_covered),
            "rbi_hpi_covered": bool(c.rbi_hpi_covered),
            "smart_city": bool(c.smart_city),
            "is_pilot_city": bool(c.is_pilot),
            "data_availability_status": c.data_availability_status,
            "forecast_available": bool(c.forecast_available),
            "real_data_coverage_score": round(float(c.real_data_coverage_score or 0.0), 4),
            "data_coverage_score_legacy": round(float(c.data_coverage_score or 0.0), 4),
            "last_verified_date": c.last_verified_date.isoformat() if c.last_verified_date else None,
            "source_attribution": c.source_attribution,
        }
        for c in cities
    ]

    localities = db.query(Locality).order_by(Locality.city_id.asc(), Locality.name.asc()).all()
    localities_rows = [
        {
            "id": loc.id,
            "city_id": loc.city_id,
            "city_name": city_by_id[loc.city_id].name if loc.city_id in city_by_id else None,
            "state_name": state_by_id[city_by_id[loc.city_id].state_id].name
            if loc.city_id in city_by_id and city_by_id[loc.city_id].state_id in state_by_id
            else None,
            "name": loc.name,
            "urban_area_name": loc.urban_area_name,
            "zone": loc.zone,
            "pin_code": loc.pin_code,
            "latitude": loc.latitude,
            "longitude": loc.longitude,
            "has_geojson_boundary": bool(loc.boundary_geojson),
            "data_availability_status": loc.data_availability_status,
            "is_pilot_demonstration": bool(city_by_id[loc.city_id].is_pilot) if loc.city_id in city_by_id else False,
            "source_attribution": loc.source_attribution,
        }
        for loc in localities
    ]

    rbi_rows = [
        {
            "id": idx.id,
            "index_name": idx.index_name,
            "index_series": idx.index_series,
            "period_date": idx.period_date.isoformat(),
            "index_value": idx.index_value,
            "base_period": idx.base_period,
            "yoy_change_pct": idx.yoy_change_pct,
            "quarter": (idx.raw_payload_json or {}).get("quarter"),
            "is_synthetic": bool(idx.is_synthetic),
            "data_origin": idx.data_origin,
        }
        for idx in db.query(MarketIndex).filter(MarketIndex.is_synthetic.is_(False)).order_by(MarketIndex.period_date.asc()).all()
    ]

    metro_rows = [
        {
            "id": inf.id,
            "city_id": inf.city_id,
            "city_name": city_by_id[inf.city_id].name if inf.city_id in city_by_id else None,
            "name": inf.name,
            "category": inf.category,
            "status": inf.status,
            "corridor_or_line": inf.corridor_or_line,
            "latitude": inf.latitude,
            "longitude": inf.longitude,
            "verification_status": inf.verification_status,
            "is_synthetic": bool(inf.is_synthetic),
            "data_origin": inf.data_origin,
            "source_url": inf.source_url,
            "note": "Reference transit proximity metadata only — does not prove causal property price appreciation.",
        }
        for inf in db.query(InfrastructureProject)
        .filter(InfrastructureProject.is_synthetic.is_(False))
        .order_by(InfrastructureProject.id.asc())
        .all()
    ]

    census_rows = [
        {
            "indicator_code": ind.indicator_code,
            "geography": ind.geography,
            "period_date": ind.period_date.isoformat(),
            "population_2011": int(ind.value),
            "unit": ind.unit,
            "is_synthetic": bool(ind.is_synthetic),
            "data_origin": ind.data_origin,
        }
        for ind in db.query(EconomicIndicator)
        .filter(EconomicIndicator.data_origin == "census_of_india_2011")
        .order_by(EconomicIndicator.geography.asc())
        .all()
    ]

    files: Dict[str, Any] = {}
    files["states_and_uts"] = _write_csv_and_json(out, "states_and_uts", states_rows)
    files["districts"] = _write_csv_and_json(out, "districts", districts_rows)
    files["cities_and_urban_centres"] = _write_csv_and_json(out, "cities_and_urban_centres", cities_rows)
    files["localities"] = _write_csv_and_json(out, "localities", localities_rows)
    files["official_rbi_hpi_all_india"] = _write_csv_and_json(out, "official_rbi_hpi_all_india", rbi_rows)
    files["official_mohua_metro_infrastructure"] = _write_csv_and_json(out, "official_mohua_metro_infrastructure", metro_rows)
    files["census_2011_state_populations"] = _write_csv_and_json(out, "census_2011_state_populations", census_rows)

    inventory = build_location_inventory(db)
    inv_path = out / "location_inventory.json"
    inv_path.write_text(json.dumps(inventory, indent=2, default=str), encoding="utf-8")
    csv_report = export_missing_data_csv(inventory)
    missing_csv_path = out / "missing_data_report.csv"
    missing_csv_path.write_text(csv_report, encoding="utf-8")
    files["location_inventory_json"] = str(inv_path)
    files["missing_data_report_csv"] = str(missing_csv_path)

    data_dictionary = {
        "schema_version": "2026.12.national-v1",
        "generated_at": exported_at,
        "integrity_principles": [
            "Never mark synthetic demonstration records as verified market observations.",
            "Never inflate real_data_coverage_score from synthetic pilot rows.",
            "Newly added cities without verified price/rent feeds remain data_collection_pending with real_data_coverage_score=0.0.",
            "Census of India population counts explicitly record reference year 2011; post-2011 bifurcated states/UTs store NULL rather than unverified estimates.",
        ],
        "tables": {
            "states_and_uts": {
                "primary_key": "id",
                "record_count": len(states_rows),
                "fields": {
                    "lgd_code": "Local Government Directory State/UT code (Ministry of Panchayati Raj)",
                    "census_2011_code": "Census 2011 State/UT code ('00' for post-2011 entities Telangana, Ladakh, merged DNHDD)",
                    "is_union_territory": "Boolean separating 28 States (false) from 8 Union Territories (true)",
                    "census_2011_population": "Official 2011 Census population (NULL where state boundaries changed post-2011)",
                },
            },
            "districts": {"primary_key": "id", "foreign_keys": ["state_id -> states.id"], "record_count": len(districts_rows)},
            "cities_and_urban_centres": {
                "primary_key": "id",
                "foreign_keys": ["state_id -> states.id", "district_id -> districts.id"],
                "record_count": len(cities_rows),
                "fields": {
                    "nhb_residex_covered": "Boolean flag indicating official NHB RESIDEX 50-city housing price index coverage (connector pending)",
                    "rbi_hpi_covered": "Boolean flag indicating RBI Quarterly HPI 18-city basket inclusion",
                    "smart_city": "Boolean flag indicating MoHUA Smart Cities Mission coverage",
                    "real_data_coverage_score": "0.0..1.0 share backed exclusively by verified non-synthetic market observations",
                    "data_coverage_score_legacy": "Legacy coverage indicator distinguishing synthetic demonstration pilot depth from verified coverage",
                },
            },
            "official_rbi_hpi_all_india": {"record_count": len(rbi_rows), "is_synthetic": False, "base_period": "FY 2022-23 = 100"},
            "official_mohua_metro_infrastructure": {"record_count": len(metro_rows), "is_synthetic": False},
        },
    }
    dict_path = out / "data_dictionary.json"
    dict_path.write_text(json.dumps(data_dictionary, indent=2), encoding="utf-8")
    files["data_dictionary"] = str(dict_path)

    source_manifest = {
        "manifest_version": "2026.12.national-v1",
        "generated_at": exported_at,
        "verified_reference_cutoff": VERIFIED_REF_DATE.isoformat(),
        "sources": [
            {
                "id": "lgd_mopr",
                "name": "Local Government Directory (LGD), Ministry of Panchayati Raj",
                "url": "https://lgdirectory.gov.in/",
                "scope": "28 States, 8 Union Territories, administrative capitals & official LGD codes",
                "license_or_terms": "Public Government Open Reference Data (India)",
                "is_synthetic": False,
                "verification_status": "verified_public_authority",
            },
            {
                "id": "census_india_2011",
                "name": "Office of the Registrar General & Census Commissioner, India (Census 2011)",
                "url": "https://censusindia.gov.in/",
                "scope": "State/UT populations (ref year 2011), Million-Plus UAs, Statutory Cities/Towns",
                "license_or_terms": "Census of India Open Demographic Reference (NDSAP compatible)",
                "is_synthetic": False,
                "observation_reference_date": "2011-03-01",
                "limitations": "No official decennial Census conducted after 2011; post-2011 bifurcations (Telangana 2014, Ladakh 2019) intentionally left NULL.",
            },
            {
                "id": "rbi_hpi_all_india",
                "name": "Reserve Bank of India — Quarterly House Price Index (Base 2022-23 = 100)",
                "url": "https://www.rbi.org.in/",
                "scope": "All-India Quarterly HPI index values and YoY % change (Q2 FY26 to Q2 FY27) & 18-city RBI HPI coverage metadata",
                "is_synthetic": False,
                "verification_status": "verified_public_authority",
                "limitations": "National All-India aggregate index values imported from published RBI press releases; automated DBIE city-level API adapter remains unauthenticated.",
            },
            {
                "id": "nhb_residex_catalog",
                "name": "National Housing Bank (NHB) RESIDEX 50-City Coverage Registry",
                "url": "https://residex.nhbonline.org.in/",
                "scope": "Official 50-city NHB RESIDEX coverage flags (`nhb_residex_covered`)",
                "is_synthetic": False,
                "limitations": "Coverage metadata only; city-quarter RESIDEX HPI values require commercial/institutional ingestion.",
            },
            {
                "id": "mohua_metro_smart_cities",
                "name": "Ministry of Housing and Urban Affairs (MoHUA) — Metro Rail & Smart Cities Mission",
                "url": "https://mohua.gov.in/",
                "scope": "17 non-NCR operational/under-construction Metro Rail corridors and Smart Cities coverage flags",
                "is_synthetic": False,
                "limitations": "Public infrastructure status reference; no causal price uplift implied.",
            },
            {
                "id": "prophecy_synthetic_pilot",
                "name": "PROPHECY Internal Synthetic Demonstration Generator",
                "url": "internal://synthetic-demo",
                "scope": "Delhi, Noida, Greater Noida, Ghaziabad, Gurugram locality synthetic demonstration observations & 23 localities",
                "is_synthetic": True,
                "verification_status": "synthetic_baseline",
                "limitations": "Strictly labeled synthetic demonstration data for offline ML pipeline and UI validation.",
            },
        ],
    }
    manifest_path = out / "source_manifest.json"
    manifest_path.write_text(json.dumps(source_manifest, indent=2), encoding="utf-8")
    files["source_manifest"] = str(manifest_path)

    return {
        "exported_at": exported_at,
        "output_dir": str(out),
        "files": files,
        "inventory_summary": {
            "database_totals": inventory["database_totals"],
            "classification_breakdown": inventory["classification_breakdown"],
        },
    }
