import json
import re
import uuid
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy.orm import Session

from ai_agent.schemas import AgentCitation, AgentStructuredResponse, ToolCallTrace
from ai_agent.tools import (
    tool_check_data_freshness,
    tool_compare_localities,
    tool_estimate_property_valuation,
    tool_generate_market_report,
    tool_retrieve_locality_information,
    tool_retrieve_market_observations,
    tool_retrieve_model_evaluation_metrics,
    tool_retrieve_official_housing_indices,
    tool_retrieve_validated_forecasts,
    tool_search_verified_news,
)
from backend.app.core.config import get_settings
from backend.app.core.security import sanitize_untrusted_document
from backend.app.db.models import AgentConversation, City, Locality


DISALLOWED_TRANSACTION_PATTERNS = [
    re.compile(r"\b(buy|purchase|sell|transfer\s+funds|execute\s+transaction|book\s+flat)\b.*\b(for\s+me|autonomously|now)\b", re.IGNORECASE),
]


def _find_mentioned_localities(db: Session, query: str) -> List[str]:
    locs = db.query(Locality).all()
    q_lower = query.lower()
    matched = [l.name for l in locs if l.name.lower() in q_lower]
    if not matched and "noida extension" in q_lower:
        matched.append("Techzone IV (Noida Ext)")
    return matched


def _find_mentioned_cities(db: Session, query: str) -> List[str]:
    cities = db.query(City).all()
    q_lower = query.lower()
    return [c.name for c in cities if c.name.lower() in q_lower]


def _extract_area_sqft(query: str) -> float:
    m = re.search(r"(\d{3,5})\s*(sq\.?\s*ft|sqft|square\s*feet)", query, re.IGNORECASE)
    return float(m.group(1)) if m else 1500.0


def _extract_bhk(query: str) -> int:
    m = re.search(r"(\d)\s*bhk", query, re.IGNORECASE)
    return int(m.group(1)) if m else 3


def _extract_horizon(query: str) -> int:
    m = re.search(r"(3|6|12|24|36)\s*(month|months|m\b)", query, re.IGNORECASE)
    return int(m.group(1)) if m else 12


def _call_optional_llm(query: str, tool_payload: Dict[str, Any]) -> Optional[str]:
    """
    If LLM_PROVIDER and LLM_API_KEY are configured, synthesizes a grounded narrative
    strictly constrained to tool_payload. Returns None if unconfigured or unreachable.
    """
    settings = get_settings()
    if not settings.LLM_API_KEY or settings.LLM_PROVIDER == "none":
        return None

    system_instruction = (
        "You are PROPHECY AI, a real-estate intelligence analyst for India. "
        "CRITICAL RULES: Use ONLY numbers and facts present in the JSON TOOL_OUTPUTS below. "
        "Never invent prices, transactions, news, or accuracy claims. "
        "Explicitly distinguish synthetic_demo data from live observed data, and state model limitations."
    )
    user_content = f"USER QUESTION: {query}\n\nTOOL_OUTPUTS:\n{json.dumps(tool_payload, default=str)[:9000]}"

    try:
        if settings.LLM_PROVIDER == "openai":
            resp = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.LLM_API_KEY}"},
                json={
                    "model": settings.LLM_MODEL,
                    "temperature": 0.1,
                    "messages": [
                        {"role": "system", "content": system_instruction},
                        {"role": "user", "content": user_content},
                    ],
                },
                timeout=15.0,
            )
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"]
        if settings.LLM_PROVIDER == "gemini":
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/{settings.LLM_MODEL}"
                f":generateContent?key={settings.LLM_API_KEY}"
            )
            resp = httpx.post(
                url,
                json={
                    "contents": [{"parts": [{"text": f"{system_instruction}\n\n{user_content}"}]}],
                    "generationConfig": {"temperature": 0.1},
                },
                timeout=15.0,
            )
            resp.raise_for_status()
            return resp.json()["candidates"][0]["content"]["parts"][0]["text"]
    except Exception:
        return None
    return None


def run_agent_query(
    db: Session,
    raw_query: str,
    user_id: Optional[int] = None,
    session_id: Optional[str] = None,
) -> AgentStructuredResponse:
    sid = session_id or str(uuid.uuid4())
    clean_query = sanitize_untrusted_document(raw_query, max_len=1200)
    q_lower = clean_query.lower()

    # Safeguard: Refuse autonomous property transactions
    for pat in DISALLOWED_TRANSACTION_PATTERNS:
        if pat.search(clean_query):
            resp = AgentStructuredResponse(
                intent="disallowed_autonomous_transaction",
                answer_markdown=(
                    "PROPHECY AI is a market intelligence and analytical decision-support system. "
                    "I cannot execute property purchases, sales, bookings, or financial transactions."
                ),
                key_findings=["Autonomous financial or property transactions are strictly prohibited."],
                tools_executed=[],
                citations=[],
                data_freshness="N/A",
                limitations=["Advisory analytics only; no transaction execution capability."],
                refusal_or_caution="Request blocked by financial transaction safeguard.",
                session_id=sid,
            )
            db.add(
                AgentConversation(
                    user_id=user_id,
                    session_id=sid,
                    user_query=clean_query,
                    intent=resp.intent,
                    structured_response_json=resp.model_dump(),
                )
            )
            db.commit()
            return resp

    mentioned_locs = _find_mentioned_localities(db, clean_query)
    mentioned_cities = _find_mentioned_cities(db, clean_query)
    tools_trace: List[ToolCallTrace] = []
    tool_outputs: Dict[str, Any] = {}
    citations: List[AgentCitation] = []
    limitations: List[str] = []
    key_findings: List[str] = []
    model_info_out: Optional[Dict[str, Any]] = None

    # Always check freshness so every answer reports data state honestly
    freshness = tool_check_data_freshness(db)
    tools_trace.append(
        ToolCallTrace(
            tool_name="check_data_freshness",
            arguments={},
            summary=f"Checked {len(freshness['sources'])} registered data sources.",
        )
    )
    tool_outputs["data_freshness"] = freshness

    # Deterministic intent routing & backend tool execution
    if ("compare" in q_lower or "vs" in q_lower) and len(mentioned_locs) >= 2:
        intent = "compare_localities"
        comp = tool_compare_localities(db, mentioned_locs[0], mentioned_locs[1])
        tools_trace.append(
            ToolCallTrace(
                tool_name="compare_localities",
                arguments={"locality_a": mentioned_locs[0], "locality_b": mentioned_locs[1]},
                summary=f"Compared {mentioned_locs[0]} vs {mentioned_locs[1]}.",
            )
        )
        tool_outputs["comparison"] = comp
        a, b = comp.get("locality_a"), comp.get("locality_b")
        if a and b:
            key_findings.append(
                f"{a['locality']} ({a['city']}): Asking ₹{a['latest_asking_psf_inr']:,.0f}/sqft "
                f"(Registered ₹{a['latest_registered_psf_inr']:,.0f}/sqft, YoY {a['asking_yoy_pct']}%)"
            )
            key_findings.append(
                f"{b['locality']} ({b['city']}): Asking ₹{b['latest_asking_psf_inr']:,.0f}/sqft "
                f"(Registered ₹{b['latest_registered_psf_inr']:,.0f}/sqft, YoY {b['asking_yoy_pct']}%)"
            )
            limitations.append(f"Data origin: {a['data_origin']} / {b['data_origin']}.")

    elif any(k in q_lower for k in ["valuat", "worth", "price of a", "estimate", "bhk"]):
        intent = "property_valuation"
        loc_target = mentioned_locs[0] if mentioned_locs else "Sector 62"
        area = _extract_area_sqft(clean_query)
        bhk = _extract_bhk(clean_query)
        val = tool_estimate_property_valuation(db, locality_name=loc_target, built_up_area_sqft=area, bedrooms=bhk)
        tools_trace.append(
            ToolCallTrace(
                tool_name="estimate_property_valuation",
                arguments={"locality_name": loc_target, "built_up_area_sqft": area, "bedrooms": bhk},
                summary=f"Estimated valuation for {bhk} BHK ({area:.0f} sqft) in {loc_target}.",
            )
        )
        tool_outputs["valuation"] = val
        if val.get("estimated_value_inr") is not None:
            key_findings.append(
                f"Estimated Value: ₹{val['estimated_value_inr']:,.0f} "
                f"(₹{val['estimated_price_per_sqft_inr']:,.0f}/sqft), 80% interval "
                f"₹{val['prediction_interval_inr']['lower']:,.0f} – ₹{val['prediction_interval_inr']['upper']:,.0f}."
            )
            model_info_out = val["model_info"]
            limitations.extend(val.get("data_quality_warnings", []))
        else:
            key_findings.append(val.get("unavailable_reason") or val.get("error") or "Valuation unavailable.")
            model_info_out = val.get("model_info")
            limitations.extend(val.get("data_quality_warnings", []))

    elif any(k in q_lower for k in ["forecast", "predict", "future", "expected", "trend", "reliable", "accuracy", "model"]):
        intent = "market_forecast_and_reliability"
        horizon = _extract_horizon(clean_query)
        fc = tool_retrieve_validated_forecasts(
            db,
            locality_name=mentioned_locs[0] if mentioned_locs else None,
            city_name=mentioned_cities[0] if mentioned_cities else None,
            horizon_months=horizon,
        )
        metrics = tool_retrieve_model_evaluation_metrics(db)
        tools_trace.append(
            ToolCallTrace(
                tool_name="retrieve_validated_forecasts",
                arguments={"locality": mentioned_locs[0] if mentioned_locs else None, "city": mentioned_cities[0] if mentioned_cities else None, "horizon_months": horizon},
                summary=f"Forecast status: {fc.get('data_sufficiency_status')}",
            )
        )
        tools_trace.append(
            ToolCallTrace(
                tool_name="retrieve_model_evaluation_metrics",
                arguments={},
                summary=f"Retrieved {len(metrics['models'])} model evaluation records.",
            )
        )
        tool_outputs["forecast"] = {k: v for k, v in fc.items() if k != "historical"}
        tool_outputs["models"] = metrics
        if fc.get("forecast"):
            last_pt = fc["forecast"][-1]
            key_findings.append(
                f"{fc['geography']} ({horizon}m horizon): Projected median ₹{last_pt['predicted_median_psf']:,.0f}/sqft "
                f"(80% bounds: ₹{last_pt['lower_bound_psf']:,.0f} – ₹{last_pt['upper_bound_psf']:,.0f})."
            )
            if fc.get("validation"):
                v = fc["validation"]
                key_findings.append(
                    f"Rolling-origin backtest: WAPE={v.get('wape')}%, Directional Accuracy={v.get('directional_accuracy')}%."
                )
        else:
            key_findings.append(f"Forecast withheld: {fc.get('reason')}")
        model_info_out = fc.get("model_info")
        limitations.extend(fc.get("limitations", []))

    elif any(k in q_lower for k in ["infra", "metro", "airport", "expressway", "news", "policy", "rera"]):
        intent = "infrastructure_and_news"
        loc_target = mentioned_locs[0] if mentioned_locs else "Sector 150"
        loc_info = tool_retrieve_locality_information(db, loc_target)
        news = tool_search_verified_news(db, query_text=mentioned_cities[0] if mentioned_cities else None)
        tools_trace.append(
            ToolCallTrace(tool_name="retrieve_locality_information", arguments={"locality": loc_target}, summary="Fetched locality & infra data.")
        )
        tools_trace.append(
            ToolCallTrace(tool_name="search_verified_news", arguments={"query": mentioned_cities[0] if mentioned_cities else None}, summary=f"Found {news['count']} news items.")
        )
        tool_outputs["locality_info"] = loc_info
        tool_outputs["news"] = news
        for p in loc_info.get("infrastructure_projects", [])[:3]:
            key_findings.append(f"{p['name']} ({p['status']}, target {p['expected_completion_year']}) — {p['verification_status']}.")
            citations.append(AgentCitation(source=p["name"], data_origin="curated_public_reference", url=p["source_url"], note=p["verification_status"]))
        for a in news.get("articles", [])[:3]:
            citations.append(AgentCitation(source=a["original_source"], data_origin=a["verification_status"], timestamp=a["retrieved_at"], url=a["source_url"], note=a["headline"]))

    else:
        intent = "market_overview_report"
        target_city = mentioned_cities[0] if mentioned_cities else "Noida"
        report = tool_generate_market_report(db, city_name=target_city)
        indices = tool_retrieve_official_housing_indices(db, city_name=target_city)
        tools_trace.append(
            ToolCallTrace(tool_name="generate_market_report", arguments={"city_name": target_city}, summary=f"Generated market snapshot for {target_city}.")
        )
        tools_trace.append(
            ToolCallTrace(tool_name="retrieve_official_housing_indices", arguments={"city_name": target_city}, summary="Checked official index availability.")
        )
        tool_outputs["report"] = report
        tool_outputs["indices"] = indices
        obs_list = report["recent_observations"]["observations"]
        if obs_list:
            top = obs_list[0]
            key_findings.append(
                f"Latest {top['city']} ({top['locality']}) {top['observation_type']}: "
                f"₹{top['median_price_sqft_inr']:,.0f}/sqft (YoY {top['yoy_change_pct']}%, origin={top['data_origin']})."
            )
        term_fc = report["forecast_12m"].get("terminal_forecast")
        if term_fc:
            key_findings.append(
                f"12-month simulated baseline forecast for {target_city}: ₹{term_fc['predicted_median_psf']:,.0f}/sqft."
            )
        limitations.append(
            "Official RBI DBIE / NHB RESIDEX / UP RERA connectors are currently in adapter_only mode; "
            "pilot figures reflect synthetic_demo baselines."
        )

    # Always attach freshness citation
    citations.append(
        AgentCitation(
            source="PROPHECY Backend Store & Source Registry",
            data_origin=freshness.get("latest_observation_origin") or "synthetic_demo",
            timestamp=freshness.get("latest_observation_collected_at"),
            note="All figures retrieved dynamically from backend database and ML engines.",
        )
    )

    llm_narrative = _call_optional_llm(clean_query, tool_outputs)
    if llm_narrative:
        answer_md = llm_narrative
    else:
        lines = [f"### PROPHECY AI Analysis ({intent.replace('_', ' ').title()})"]
        if key_findings:
            lines.append("\n**Evidence-Grounded Findings:**")
            for kf in key_findings:
                lines.append(f"- {kf}")
        else:
            lines.append("\nNo matching records met reliability thresholds for this query.")
        lines.append(
            f"\n**Data Freshness:** Latest observation collected at `{freshness.get('latest_observation_collected_at')}` "
            f"(origin: `{freshness.get('latest_observation_origin')}`)."
        )
        if limitations:
            lines.append("\n**Limitations & Disclosures:**")
            for lim in dict.fromkeys(limitations):
                lines.append(f"- {lim}")
        answer_md = "\n".join(lines)

    response = AgentStructuredResponse(
        intent=intent,
        answer_markdown=answer_md,
        key_findings=key_findings,
        tools_executed=tools_trace,
        citations=citations,
        data_freshness=f"Latest collected: {freshness.get('latest_observation_collected_at')} ({freshness.get('latest_observation_origin')})",
        model_info=model_info_out,
        limitations=list(dict.fromkeys(limitations)),
        session_id=sid,
    )

    db.add(
        AgentConversation(
            user_id=user_id,
            session_id=sid,
            user_query=clean_query,
            intent=intent,
            tools_called_json=[t.model_dump() for t in tools_trace],
            structured_response_json=response.model_dump(),
            citations_json=[c.model_dump() for c in citations],
            data_freshness_note=response.data_freshness,
            limitations_note="; ".join(response.limitations),
        )
    )
    db.commit()
    return response
