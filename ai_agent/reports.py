import io
import textwrap
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402
from sqlalchemy import desc  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from ai_agent.tools import (
    tool_check_data_freshness,
    tool_retrieve_data_trust_provenance,
    tool_retrieve_market_observations,
)
from backend.app.core.security import mask_email, sanitize_untrusted_document
from backend.app.db.models import (
    Anomaly,
    City,
    InfrastructureProject,
    Locality,
    MarketObservation,
    State,
)
from backend.app.services.investment import (
    FINANCIAL_DISCLAIMER,
    analyze_property_investment,
    get_locality_investment_context,
)
from ml_engine.forecasting.forecaster import generate_market_forecast
from ml_engine.simulation.scenario_engine import run_market_scenario_simulation
from ml_engine.surveillance.intelligence import build_surveillance_intelligence
from ml_engine.valuation.predictor import estimate_property_valuation


def _resolve_geo(db: Session, city_id: Optional[int], locality_id: Optional[int]):
    loc: Optional[Locality] = None
    city: Optional[City] = None
    state: Optional[State] = None

    if locality_id is not None:
        loc = db.query(Locality).filter(Locality.id == locality_id).first()
        if not loc:
            raise ValueError(f"Locality id {locality_id} not found.")
        city = db.query(City).filter(City.id == loc.city_id).first()
    elif city_id is not None:
        city = db.query(City).filter(City.id == city_id).first()
        if not city:
            raise ValueError(f"City id {city_id} not found.")
    else:
        city = (
            db.query(City)
            .filter(City.is_pilot.is_(True))
            .order_by(City.data_coverage_score.desc())
            .first()
        )
        if not city:
            city = db.query(City).first()

    if city and city_id is not None and loc and loc.city_id != city_id:
        raise ValueError(f"Locality '{loc.name}' does not belong to city_id={city_id}.")

    if city:
        state = db.query(State).filter(State.id == city.state_id).first()
    return city, state, loc


def build_research_report(
    db: Session,
    payload: Dict[str, Any],
    generated_by_email: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Compiles a structured, evidence-grounded research report across any of the 7 supported
    PROPHECY AI report workflows without fabricating missing metrics, rentals, or forecasts.
    """
    rtype = payload["report_type"]
    cat = payload.get("property_category", "apartment")
    obs_cat = cat if cat in {"apartment", "builder_floor"} else "apartment"
    seg = payload.get("property_segment", "residential")
    horizon = int(payload.get("horizon_months", 12))

    city, state, loc = _resolve_geo(db, payload.get("city_id"), payload.get("locality_id"))
    city_name = city.name if city else "India"
    state_name = state.name if state else ""
    scope_label = f"{loc.name}, {city_name}" if loc else f"{city_name}, {state_name}".strip(", ")

    freshness = tool_check_data_freshness(db)
    trust = tool_retrieve_data_trust_provenance(db, city_name=city_name if city else None)

    key_findings: List[Dict[str, str]] = []
    metrics_table: List[Dict[str, Any]] = []
    chart_series: List[Dict[str, Any]] = []
    methodology_notes: List[str] = []
    limitations: List[str] = [
        "Pilot asking/registered PSF series and demonstration forecasts carry synthetic_demo origin badges and are not live market feeds.",
    ]
    model_info: Optional[Dict[str, Any]] = None
    exec_summary = ""

    if rtype == "city_market":
        obs = tool_retrieve_market_observations(
            db, city_name=city_name, property_category=obs_cat, property_segment=seg, limit=24
        )
        items = obs.get("observations") or []
        asking = [o for o in items if o["observation_type"] == "asking_price"]
        registered = [o for o in items if o["observation_type"] == "registered_transaction"]
        infra_cnt = db.query(InfrastructureProject).filter(InfrastructureProject.city_id == city.id).count() if city else 0

        if asking:
            lat_a = asking[0]
            key_findings.append(
                {
                    "text": f"Latest Asking Median ({lat_a['locality']}, {lat_a['period_date']}): ₹{lat_a['median_price_sqft_inr']:,.0f}/sqft (YoY {lat_a['yoy_change_pct']}%).",
                    "fact_type": "observation_synthetic" if lat_a["is_synthetic"] else "verified_observation",
                }
            )
            metrics_table.append(
                {
                    "metric": "Latest Asking Price/sqft",
                    "value": f"₹{lat_a['median_price_sqft_inr']:,.0f}",
                    "unit": "INR/sqft",
                    "origin": lat_a["data_origin"],
                    "period": lat_a["period_date"],
                }
            )
        if registered:
            lat_r = registered[0]
            key_findings.append(
                {
                    "text": f"Latest Registered Deed Median ({lat_r['locality']}, {lat_r['period_date']}): ₹{lat_r['median_price_sqft_inr']:,.0f}/sqft.",
                    "fact_type": "observation_synthetic" if lat_r["is_synthetic"] else "verified_observation",
                }
            )
            metrics_table.append(
                {
                    "metric": "Latest Registered Deed/sqft",
                    "value": f"₹{lat_r['median_price_sqft_inr']:,.0f}",
                    "unit": "INR/sqft",
                    "origin": lat_r["data_origin"],
                    "period": lat_r["period_date"],
                }
            )
        if not items:
            key_findings.append(
                {
                    "text": f"{city_name} has status '{city.data_availability_status if city else 'pending'}' with zero local price observations.",
                    "fact_type": "unavailable",
                }
            )
        key_findings.append(
            {
                "text": f"Tracked public infrastructure references linked to {city_name}: {infra_cnt}.",
                "fact_type": "curated_reference",
            }
        )
        # Aggregate asking vs registered chart by period
        by_p: Dict[str, Dict[str, Any]] = {}
        for o in reversed(items):
            p = o["period_date"][:7]
            row = by_p.setdefault(p, {"label": p, "primary_value": None, "secondary_value": None, "series_a": "Asking PSF", "series_b": "Registered PSF"})
            if o["observation_type"] == "asking_price" and row["primary_value"] is None:
                row["primary_value"] = o["median_price_sqft_inr"]
            elif o["observation_type"] == "registered_transaction" and row["secondary_value"] is None:
                row["secondary_value"] = o["median_price_sqft_inr"]
        chart_series = list(by_p.values())[-12:]
        exec_summary = (
            f"City Market Intelligence Report for {scope_label} ({cat}, {seg}). "
            f"Asking listings and registered transaction prices are reported separately across {len(items)} validated observations."
        )
        methodology_notes.append("Separates asking quotes from registered transaction deeds; never mixes series.")

    elif rtype == "locality_intelligence":
        if not loc and city:
            loc = db.query(Locality).filter(Locality.city_id == city.id).first()
            scope_label = f"{loc.name}, {city_name}" if loc else scope_label
        if not loc:
            key_findings.append({"text": f"No localities registered in {city_name}.", "fact_type": "unavailable"})
            exec_summary = f"Locality Intelligence Report unavailable for {city_name}: 0 localities seeded."
        else:
            ctx = get_locality_investment_context(db, city_id=loc.city_id, locality_id=loc.id, property_category=obs_cat, property_segment=seg)
            ms = ctx["market_snapshot"]
            ha = ctx["historical_appreciation"]
            ri = ctx["rental_intelligence"]
            model_info = ctx.get("valuation_model_status")
            key_findings.append(
                {
                    "text": f"Asking Median: ₹{ms['latest_asking_psf_inr']:,.0f}/sqft vs Registered Median: "
                    + (f"₹{ms['latest_registered_psf_inr']:,.0f}/sqft" if ms["latest_registered_psf_inr"] else "Unavailable"),
                    "fact_type": "observation_synthetic" if ms["is_synthetic"] else "verified_observation",
                }
            )
            key_findings.append(
                {
                    "text": f"Verified Rental Feed Available: {ri['rental_data_available']} ({ri['note']})",
                    "fact_type": "unavailable" if not ri["rental_data_available"] else "verified_observation",
                }
            )
            if ha["available"]:
                key_findings.append(
                    {
                        "text": f"Historical Price Movement ({ha['observation_months']}m): 12M YoY {ha['latest_12m_yoy_pct']}%, CAGR {ha['annualized_cagr_pct']}% (past observation only).",
                        "fact_type": "observation_synthetic" if ha["is_synthetic"] else "verified_observation",
                    }
                )
            else:
                key_findings.append({"text": ha["note"], "fact_type": "unavailable"})
            metrics_table.extend(
                [
                    {"metric": "Asking Median PSF", "value": f"₹{ms['latest_asking_psf_inr'] or 'N/A'}", "unit": "INR/sqft", "origin": ms["data_origin"], "period": ms["latest_asking_period"]},
                    {"metric": "Registered Median PSF", "value": f"₹{ms['latest_registered_psf_inr'] or 'N/A'}", "unit": "INR/sqft", "origin": ms["data_origin"], "period": ms["latest_registered_period"]},
                    {"metric": "Validated Listings", "value": ms["validated_listings_count"], "unit": "records", "origin": ms["data_origin"], "period": ms["latest_asking_period"]},
                ]
            )
            # Load chart trend
            obs_rows = (
                db.query(MarketObservation)
                .filter(
                    MarketObservation.locality_id == loc.id,
                    MarketObservation.property_category == obs_cat,
                    MarketObservation.observation_type == "asking_price",
                )
                .order_by(MarketObservation.period_date.asc())
                .all()
            )
            chart_series = [
                {"label": o.period_date.isoformat()[:7], "primary_value": o.median_price_sqft_inr, "secondary_value": None, "series_a": "Asking PSF"}
                for o in obs_rows[-12:]
            ]
            exec_summary = f"Locality Intelligence Report for {scope_label} (coverage {loc.data_coverage_score:.0%}, origin={ms['data_origin']})."
            methodology_notes.append("Locality coverage and historical appreciation follow strict >=12-month gating.")

    elif rtype == "property_valuation":
        if not loc and city:
            loc = db.query(Locality).filter(Locality.city_id == city.id).first()
            scope_label = f"{loc.name}, {city_name}" if loc else scope_label
        area = float(payload.get("built_up_area_sqft") or 1500.0)
        val = estimate_property_valuation(
            db,
            {
                "city_id": city.id if city else None,
                "locality_id": loc.id if loc else None,
                "property_segment": seg,
                "property_type": cat,
                "built_up_area_sqft": area,
            },
        )
        model_info = val.get("model_info")
        if val.get("valuation_status") == "available":
            iv = val["prediction_interval_inr"]
            key_findings.append(
                {
                    "text": f"Estimated Value ({area:.0f} sqft {cat}): ₹{val['estimated_value_inr']:,.0f} (₹{val['estimated_price_per_sqft_inr']:,.0f}/sqft); 80% interval ₹{iv['lower']:,.0f}–₹{iv['upper']:,.0f}.",
                    "fact_type": "model_estimate",
                }
            )
            metrics_table.append(
                {"metric": "Estimated Value", "value": f"₹{val['estimated_value_inr']:,.0f}", "unit": "INR", "origin": val["model_info"]["training_data_origin"], "period": "Current"}
            )
            metrics_table.append(
                {"metric": "Estimated PSF", "value": f"₹{val['estimated_price_per_sqft_inr']:,.0f}", "unit": "INR/sqft", "origin": val["model_info"]["training_data_origin"], "period": "Current"}
            )
            for cf in (val.get("contributing_factors") or [])[:5]:
                chart_series.append(
                    {"label": cf.get("label") or cf["feature"], "primary_value": cf["impact_inr_per_sqft"], "secondary_value": None, "series_a": "SHAP Impact (INR/sqft)"}
                )
            exec_summary = f"Property Valuation Report for {area:.0f} sqft {cat} in {scope_label} using {val['model_info']['model_name']} v{val['model_info']['version']}."
        else:
            key_findings.append({"text": val.get("unavailable_reason") or "Valuation unavailable.", "fact_type": "unavailable"})
            exec_summary = f"Property Valuation withheld for {scope_label}: {val.get('unavailable_reason')}."
        limitations.extend(val.get("data_quality_warnings") or [])
        methodology_notes.append("Chronological 80/20 split with train-only locality baseline encoding and conformal intervals.")

    elif rtype == "forecast_analysis":
        fc = generate_market_forecast(
            db,
            city_id=city.id if city else None,
            locality_id=loc.id if loc else None,
            property_category=obs_cat,
            property_segment=seg,
            horizon_months=horizon,
        )
        model_info = fc.get("model_info")
        if fc.get("forecast_status") == "available" and fc.get("forecast"):
            pt_end = fc["forecast"][-1]
            v = fc.get("validation") or {}
            key_findings.append(
                {
                    "text": f"{horizon}-Month Forecast ({fc['geography']}): Projected median ₹{pt_end['predicted_median_psf']:,.0f}/sqft (80% interval ₹{pt_end['lower_bound_psf']:,.0f}–₹{pt_end['upper_bound_psf']:,.0f}).",
                    "fact_type": "simulated_forecast",
                }
            )
            key_findings.append(
                {
                    "text": f"Rolling-Origin Validation: MAE={v.get('mae')}, RMSE={v.get('rmse')}, WAPE={v.get('wape')}%, DA={v.get('directional_accuracy')}%.",
                    "fact_type": "model_estimate",
                }
            )
            chart_series = [
                {
                    "label": p["period_date"][:7],
                    "primary_value": p["predicted_median_psf"],
                    "secondary_value": p["upper_bound_psf"],
                    "series_a": "Forecast Median PSF",
                    "series_b": "Upper 80% Bound",
                }
                for p in fc["forecast"]
            ]
            metrics_table.extend(
                [
                    {"metric": f"{horizon}m Forecast Median", "value": f"₹{pt_end['predicted_median_psf']:,.0f}", "unit": "INR/sqft", "origin": "simulated_forecast", "period": pt_end["period_date"]},
                    {"metric": "Backtest WAPE", "value": f"{v.get('wape')}%", "unit": "%", "origin": "rolling_origin_backtest", "period": "Out-of-sample"},
                ]
            )
            exec_summary = f"{horizon}-Month Forecast Report for {fc['geography']} (simulated baseline projection, NOT a guaranteed price)."
        else:
            key_findings.append({"text": fc.get("reason") or "Insufficient history for forecast.", "fact_type": "unavailable"})
            exec_summary = f"Forecast Report withheld for {scope_label}: {fc.get('reason')}."
        limitations.extend(fc.get("limitations") or [])
        methodology_notes.append("Rolling-origin out-of-sample evaluation against NaiveDriftBaseline with empirical quantile intervals.")

    elif rtype == "locality_comparison":
        ids = list(dict.fromkeys(payload.get("compare_locality_ids") or []))
        if not ids:
            default_locs = db.query(Locality).order_by(Locality.data_coverage_score.desc()).limit(2).all()
            ids = [l.id for l in default_locs]
        comp_locs = db.query(Locality).filter(Locality.id.in_(ids)).all()
        for cl in comp_locs:
            c_row = db.query(City).filter(City.id == cl.city_id).first()
            obs_row = (
                db.query(MarketObservation)
                .filter(MarketObservation.locality_id == cl.id, MarketObservation.observation_type == "asking_price", MarketObservation.property_category == obs_cat)
                .order_by(desc(MarketObservation.period_date))
                .first()
            )
            psf_v = obs_row.median_price_sqft_inr if obs_row else cl.median_price_sqft_inr
            key_findings.append(
                {
                    "text": f"{cl.name} ({c_row.name if c_row else ''}): Asking PSF "
                    + (f"₹{psf_v:,.0f}/sqft" if psf_v else "Unavailable")
                    + f" | Coverage {cl.data_coverage_score:.0%} | Status {cl.data_availability_status}.",
                    "fact_type": "observation_synthetic" if (obs_row and obs_row.is_synthetic) else "unavailable",
                }
            )
            metrics_table.append(
                {
                    "metric": f"{cl.name} Asking PSF",
                    "value": f"₹{psf_v:,.0f}" if psf_v else "Unavailable",
                    "unit": "INR/sqft",
                    "origin": obs_row.data_origin if obs_row else cl.data_availability_status,
                    "period": obs_row.period_date.isoformat() if obs_row else "N/A",
                }
            )
            if psf_v:
                chart_series.append({"label": cl.name, "primary_value": psf_v, "secondary_value": None, "series_a": "Asking PSF"})
        exec_summary = f"Unranked Cross-Locality Comparison across {len(comp_locs)} localities (overall_ranking_applied=false)."
        methodology_notes.append("No composite locality rank or score assigned; differences reflect individual observed series.")

    elif rtype == "investment_yield":
        if payload.get("purchase_price_inr"):
            inv = analyze_property_investment(
                db,
                {
                    "city_id": city.id if city else 1,
                    "locality_id": loc.id if loc else None,
                    "property_segment": seg,
                    "property_type": cat,
                    "purchase_price_source": "user_input",
                    "purchase_price_inr": payload["purchase_price_inr"],
                    "expected_monthly_rent_inr": payload.get("expected_monthly_rent_inr"),
                },
            )
            m_inv = inv["metrics"]
            if m_inv["yield_status"] == "calculated":
                key_findings.append(
                    {
                        "text": f"User-Assumption Gross Yield: {m_inv['gross_rental_yield_pct']}% | Net Yield: {m_inv['net_rental_yield_pct']}% ({m_inv['net_yield_completeness']}).",
                        "fact_type": "user_assumption",
                    }
                )
                for s in (inv.get("sensitivities") or {}).get("scenario_comparison") or []:
                    chart_series.append(
                        {
                            "label": s["scenario_name"][:18],
                            "primary_value": s["gross_rental_yield_pct"],
                            "secondary_value": s["net_rental_yield_pct"],
                            "series_a": "Gross Yield %",
                            "series_b": "Net Yield %",
                        }
                    )
            else:
                key_findings.append(
                    {"text": "Expected monthly rent was not supplied; yield calculation withheld cleanly.", "fact_type": "unavailable"}
                )
            limitations.extend(inv.get("assumptions_and_disclosures") or [])
        else:
            lctx = get_locality_investment_context(db, city_id=city.id if city else 1, locality_id=loc.id if loc else None, property_category=obs_cat, property_segment=seg)
            ri = lctx["rental_intelligence"]
            ha = lctx["historical_appreciation"]
            key_findings.append({"text": f"Verified Rental Feed: Unavailable ({ri['note']})", "fact_type": "unavailable"})
            if ha["available"]:
                key_findings.append(
                    {
                        "text": f"Historical Capital Appreciation ({ha['observation_months']}m): CAGR {ha['annualized_cagr_pct']}% (not a future return guarantee).",
                        "fact_type": "observation_synthetic" if ha["is_synthetic"] else "verified_observation",
                    }
                )
        exec_summary = f"Investment & Rental Yield Intelligence Report for {scope_label}."
        limitations.append(FINANCIAL_DISCLAIMER)
        methodology_notes.append("Clearly separates user-entered assumptions and hypothetical sensitivity runs from verified market observations.")

    elif rtype == "market_surveillance":
        intel = build_surveillance_intelligence(db, city_id=city.id if city else None, locality_id=loc.id if loc else None)
        anom_q = db.query(Anomaly)
        if loc:
            anom_q = anom_q.filter(Anomaly.locality_id == loc.id)
        elif city:
            anom_q = anom_q.filter(Anomaly.city_id == city.id)
        anomalies = anom_q.order_by(desc(Anomaly.detected_at)).limit(10).all()
        dv = intel.get("detector_validation") or {}
        model_info = dv
        for a in anomalies[:5]:
            key_findings.append(
                {
                    "text": f"[{a.anomaly_category}/{a.severity}] {sanitize_untrusted_document(a.explanation, 220)}",
                    "fact_type": "observation_synthetic",
                }
            )
            chart_series.append(
                {"label": a.anomaly_type[:16], "primary_value": round(a.anomaly_score, 3), "secondary_value": None, "series_a": "Anomaly Score"}
            )
        if not anomalies:
            key_findings.append({"text": "No open or historical anomalies recorded for this scope.", "fact_type": "verified_observation"})
        limitations.append(intel.get("non_causation_disclosure") or "Infrastructure proximity never establishes causation.")
        exec_summary = f"Market Surveillance Report for {scope_label}: {len(anomalies)} anomalies inspected, separating data_quality vs market_shift."
        methodology_notes.append("IsolationForest + MAD Z-Score + DBSCAN spatial clustering + QoQ change-point detector validation.")

    elif rtype == "market_scenario":
        sc_assump = dict(payload.get("scenario_assumptions") or {})
        sc_assump.setdefault("city_id", city.id if city else 1)
        if loc and "locality_id" not in sc_assump:
            sc_assump["locality_id"] = loc.id
        sc_assump.setdefault("horizon_months", horizon)
        sim = run_market_scenario_simulation(db, assumptions=sc_assump, scenario_name=f"Report Scenario ({scope_label})", include_comparison=True)
        if sim.get("simulation_status") == "unavailable":
            key_findings.append({"text": sim.get("unavailable_reason") or "Scenario unavailable.", "fact_type": "unavailable"})
            exec_summary = f"Hypothetical Market Scenario Report withheld for {scope_label}: insufficient baseline data."
        else:
            so = sim["scenario_outputs"]
            model_info = sim["baseline_anchor"].get("forecast_model_info")
            key_findings.append(
                {
                    "text": f"Projected Hypothetical PSF ({horizon}m): ₹{so['projected_psf_inr']:,.0f}/sqft ({so['price_adjustment_pct']:+.2f}% vs baseline anchor ₹{so['anchor_psf_inr']:,.0f}/sqft).",
                    "fact_type": "hypothetical_scenario",
                }
            )
            for cr in sim.get("scenario_comparison") or []:
                chart_series.append(
                    {"label": cr["scenario_label"][:18], "primary_value": cr["projected_psf_inr"], "secondary_value": None, "series_a": "Scenario PSF (INR/sqft)"}
                )
                metrics_table.append(
                    {"metric": cr["scenario_label"], "value": f"₹{cr['projected_psf_inr']:,.0f}", "unit": "INR/sqft", "origin": "hypothetical_scenario", "period": f"{horizon}m horizon"}
                )
            exec_summary = f"Hypothetical Scenario Comparison Report for {scope_label} (NOT a forecast or market fact)."
        limitations.extend(sim.get("limitations") or [])
        methodology_notes.append("Combines Engine A/B baseline anchors, parameterized stress coefficients, and Phase 4 deterministic yield math.")

    elif rtype == "operational_health":
        from ai_agent.ops_tools import (
            tool_get_automation_health,
            tool_get_city_model_coverage,
            tool_get_data_source_health,
            tool_get_model_drift_report,
            tool_get_notification_delivery_status,
            tool_get_operational_period_comparison,
            tool_get_quarantine_summary,
        )

        period = payload.get("period") or "last_24h"
        if period == "last_7d":
            hours = 168
        elif period == "last_30d":
            hours = 720
        elif period == "custom" and payload.get("start_date") and payload.get("end_date"):
            sd = payload["start_date"]
            ed = payload["end_date"]
            if isinstance(sd, str):
                sd = datetime.fromisoformat(sd).date()
            if isinstance(ed, str):
                ed = datetime.fromisoformat(ed).date()
            hours = max(24, min(720, ((ed - sd).days + 1) * 24))
        else:
            hours = 24

        scope_label = f"Platform Operations ({period})"
        auto_h = tool_get_automation_health(db)
        cmp_h = tool_get_operational_period_comparison(db, hours=hours)
        src_h = tool_get_data_source_health(db)
        dq_h = tool_get_quarantine_summary(db)
        drift_h = tool_get_model_drift_report(db)
        cov_h = tool_get_city_model_coverage(db)
        notif_h = tool_get_notification_delivery_status(db)

        cur = cmp_h.get("current_period") or {}
        prev = cmp_h.get("previous_period") or {}
        sched = auto_h.get("scheduler") or {}
        evt_m = auto_h.get("event_metrics") or {}
        scorecard = dq_h.get("quality_scorecard") or {}

        key_findings.extend(
            [
                {
                    "text": (
                        f"Scheduler State: {sched.get('scheduler_state')} (running={sched.get('running')}), "
                        f"{cur.get('job_executions_total', 0)} job run(s) in period ({cur.get('job_executions_success', 0)} succeeded, "
                        f"{cur.get('job_executions_failed', 0)} failed vs {prev.get('job_executions_failed', 0)} prior period)."
                    ),
                    "fact_type": "verified_system_telemetry",
                },
                {
                    "text": (
                        f"Event Outbox: pending={evt_m.get('pending_event_count', 0)}, processed={evt_m.get('processed_event_count', 0)}, "
                        f"failed={evt_m.get('failed_event_count', 0)}; in-app unread notifications={notif_h.get('unread_count', 0)}, "
                        f"email_delivery={(notif_h.get('channels') or {}).get('email', {}).get('status')}."
                    ),
                    "fact_type": "verified_system_telemetry",
                },
                {
                    "text": (
                        f"Data Sources & Quality: verified_live_sources={src_h.get('verified_live_count', 0)}/{src_h.get('total_sources', 0)}, "
                        f"trust_score={scorecard.get('overall_data_trust_score')}/100, real_listings={dq_h.get('real_listings', 0)}, "
                        f"synthetic_listings={dq_h.get('synthetic_listings', 0)}, quarantined={dq_h.get('quarantined_table_count', 0)}."
                    ),
                    "fact_type": "synthetic_demo" if dq_h.get("real_listings", 0) == 0 else "verified_system_telemetry",
                },
                {
                    "text": (
                        f"Model & Surveillance: drift_overall_status={drift_h.get('overall_status')}, "
                        f"registered_models={len(cov_h.get('registered_models') or [])}, anomalies_detected_in_period={cur.get('anomalies_detected', 0)}."
                    ),
                    "fact_type": "synthetic_demo" if drift_h.get("data_classification") == "synthetic_demo" else "verified_system_telemetry",
                },
            ]
        )

        metrics_table.extend(
            [
                {"metric": "Job Executions (Period)", "value": cur.get("job_executions_total", 0), "unit": "runs", "origin": "verified_system_telemetry", "period": period},
                {"metric": "Failed Job Executions", "value": cur.get("job_executions_failed", 0), "unit": "runs", "origin": "verified_system_telemetry", "period": period},
                {"metric": "Pending / Failed Events", "value": f"{evt_m.get('pending_event_count', 0)} / {evt_m.get('failed_event_count', 0)}", "unit": "events", "origin": "verified_system_telemetry", "period": "live"},
                {"metric": "Verified Live Data Sources", "value": src_h.get("verified_live_count", 0), "unit": f"of {src_h.get('total_sources', 0)}", "origin": "verified_system_telemetry", "period": "live"},
                {"metric": "Overall Data Trust Score", "value": scorecard.get("overall_data_trust_score"), "unit": "/100", "origin": "synthetic_demo" if dq_h.get("real_listings", 0) == 0 else "mixed", "period": "live"},
                {"metric": "Model Drift Status", "value": str(drift_h.get("overall_status")), "unit": "status", "origin": str(drift_h.get("data_classification")), "period": "live"},
            ]
        )
        chart_series.extend(
            [
                {"label": "Jobs Succeeded", "primary_value": float(cur.get("job_executions_success", 0)), "secondary_value": float(prev.get("job_executions_success", 0)), "series_a": f"Operational Counts ({period} vs prior)"},
                {"label": "Jobs Failed", "primary_value": float(cur.get("job_executions_failed", 0)), "secondary_value": float(prev.get("job_executions_failed", 0))},
                {"label": "Events Processed", "primary_value": float(cur.get("events_processed", 0)), "secondary_value": float(prev.get("events_processed", 0))},
                {"label": "Anomalies", "primary_value": float(cur.get("anomalies_detected", 0)), "secondary_value": float(prev.get("anomalies_detected", 0))},
            ]
        )
        exec_summary = (
            f"Operational Health Report ({period}, {hours}h window): Scheduler state={sched.get('scheduler_state')}, "
            f"{cur.get('job_executions_success', 0)}/{cur.get('job_executions_total', 0)} jobs succeeded, "
            f"{evt_m.get('failed_event_count', 0)} failed events, {src_h.get('verified_live_count', 0)} verified live sources, "
            f"drift status='{drift_h.get('overall_status')}'. All external unconfigured sources remain disclosed as unavailable; no auto-retraining occurred."
        )
        methodology_notes.extend(
            [
                "Aggregates read-only operational telemetry across AutomationEngine, EventProcessor, WorkflowOrchestrator, DataTrustCentre, ModelDriftMonitor, and NotificationCentre.",
                f"Period window covers {hours} hours ending at report generation UTC timestamp compared against prior {hours}-hour baseline.",
            ]
        )
        if not cmp_h.get("previous_period_has_history"):
            limitations.append(f"Previous {hours}h baseline window had zero automation/event records for historical delta comparison.")
        if src_h.get("verified_live_count", 0) == 0:
            limitations.append("External real-estate sources are currently adapter_only/auth_required and are NOT reported as verified live feeds.")
        if dq_h.get("real_listings", 0) == 0:
            limitations.append("Property listings and drift/surveillance baselines currently reflect synthetic demonstration cohorts.")

    return {
        "report_id": str(uuid.uuid4())[:12],
        "report_type": rtype,
        "title": f"PROPHECY AI — {rtype.replace('_', ' ').title()} Report ({scope_label})",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "generated_by": mask_email(generated_by_email) if generated_by_email else "authenticated_user",
        "scope": {
            "city": city_name,
            "state": state_name,
            "locality": loc.name if loc else None,
            "property_category": cat,
            "property_segment": seg,
            "data_availability_status": loc.data_availability_status if loc else (city.data_availability_status if city else "unknown"),
        },
        "executive_summary": exec_summary,
        "key_findings": key_findings,
        "metrics_table": metrics_table,
        "chart_series": chart_series,
        "sources_and_timestamps": trust.get("sources") or [],
        "data_freshness": freshness,
        "methodology_and_assumptions": methodology_notes,
        "model_info": model_info,
        "limitations_and_disclosures": list(dict.fromkeys(limitations)),
    }


def _pdf_safe(text: str) -> str:
    return (text or "").replace("₹", "INR ").replace("—", "-").replace("–", "-")


def render_research_report_pdf(report: Dict[str, Any]) -> bytes:
    """
    Renders a multi-page publication-clean PDF report using Matplotlib PdfPages (Agg backend).
    Returns raw PDF bytes.
    """
    plt.rcParams["text.parse_math"] = False
    buf = io.BytesIO()
    with PdfPages(buf) as pdf:
        # Page 1: Header, Executive Summary, Key Findings, Chart
        fig = plt.figure(figsize=(8.5, 11.0))
        fig.patch.set_facecolor("#ffffff")
        y = 0.94

        def _draw_wrapped(text: str, fontsize: int = 9, color: str = "#1e293b", weight: str = "normal", indent: float = 0.06, width: int = 94, step: float = 0.018):
            nonlocal y
            for line in textwrap.wrap(_pdf_safe(text), width=width):
                fig.text(indent, y, line, fontsize=fontsize, color=color, fontweight=weight, family="sans-serif")
                y -= step

        fig.text(0.06, y, "PROPHECY AI — INDIA REAL ESTATE RESEARCH REPORT", fontsize=9, color="#0f766e", fontweight="bold")
        y -= 0.03
        _draw_wrapped(report["title"], fontsize=14, color="#0f172a", weight="bold", width=62, step=0.025)
        _draw_wrapped(
            f"Report ID: {report['report_id']}  |  Generated: {report['generated_at'][:19]}Z  |  User: {report.get('generated_by')}",
            fontsize=8,
            color="#475569",
            width=105,
            step=0.016,
        )
        y -= 0.012
        fig.text(0.06, y, "Executive Summary", fontsize=11, color="#0f172a", fontweight="bold")
        y -= 0.02
        _draw_wrapped(report["executive_summary"], fontsize=9, width=95)

        y -= 0.012
        fig.text(0.06, y, "Key Findings (With Data Origin Labels)", fontsize=11, color="#0f172a", fontweight="bold")
        y -= 0.02
        for kf in (report.get("key_findings") or [])[:8]:
            _draw_wrapped(f"[{kf.get('fact_type', 'observation').upper()}] {kf.get('text', '')}", fontsize=8.5, width=96, step=0.016)

        chart = [c for c in (report.get("chart_series") or []) if c.get("primary_value") is not None]
        if chart and y > 0.30:
            ax = fig.add_axes([0.10, 0.08, 0.82, max(0.18, min(0.28, y - 0.12))])
            labels = [_pdf_safe(str(c["label"]))[:12] for c in chart]
            vals = [float(c["primary_value"]) for c in chart]
            ax.bar(range(len(labels)), vals, color="#0d9488", width=0.55)
            ax.set_xticks(range(len(labels)))
            ax.set_xticklabels(labels, rotation=28, ha="right", fontsize=7)
            ax.tick_params(axis="y", labelsize=7)
            ax.set_title(_pdf_safe(str(chart[0].get("series_a") or "Series Visualization")), fontsize=9, color="#0f172a")
            ax.grid(axis="y", linestyle="--", alpha=0.3)

        pdf.savefig(fig)
        plt.close(fig)

        # Page 2: Methodology, Sources, Model Info, and Limitations
        fig2 = plt.figure(figsize=(8.5, 11.0))
        fig2.patch.set_facecolor("#ffffff")
        y2 = 0.94

        def _draw2(text: str, fontsize: int = 8.5, color: str = "#1e293b", weight: str = "normal", width: int = 96, step: float = 0.016):
            nonlocal y2
            if y2 < 0.06:
                return
            for line in textwrap.wrap(_pdf_safe(text), width=width):
                if y2 < 0.06:
                    break
                fig2.text(0.06, y2, line, fontsize=fontsize, color=color, fontweight=weight, family="sans-serif")
                y2 -= step

        fig2.text(0.06, y2, "Metrics, Sources, Methodology & Limitations", fontsize=12, color="#0f172a", fontweight="bold")
        y2 -= 0.028

        if report.get("metrics_table"):
            _draw2("Key Metrics Table:", fontsize=10, color="#0f172a", weight="bold")
            for row in report["metrics_table"][:10]:
                _draw2(f"- {row['metric']}: {row['value']} {row['unit']} (Origin: {row['origin']}, Period: {row['period']})")
            y2 -= 0.01

        if report.get("model_info"):
            _draw2("Model Reliability & Evaluation Metadata:", fontsize=10, color="#0f172a", weight="bold")
            _draw2(f"- {report['model_info']}")
            y2 -= 0.01

        _draw2("Sources & Freshness Timestamps:", fontsize=10, color="#0f172a", weight="bold")
        for src in (report.get("sources_and_timestamps") or [])[:8]:
            _draw2(
                f"- {src.get('name')}: status={src.get('connection_status')}, verification={src.get('verification_status')}, last_success={src.get('last_success_at') or 'Never'}"
            )
        y2 -= 0.01

        _draw2("Methodology & Explicit Limitations:", fontsize=10, color="#991b1b", weight="bold")
        for m in report.get("methodology_and_assumptions") or []:
            _draw2(f"- Methodology: {m}")
        for lim in report.get("limitations_and_disclosures") or []:
            _draw2(f"- Limitation: {lim}", color="#475569")

        pdf.savefig(fig2)
        plt.close(fig2)

    buf.seek(0)
    return buf.read()
