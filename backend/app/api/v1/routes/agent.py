from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from sqlalchemy import desc
from sqlalchemy.orm import Session

from ai_agent.operational import run_operational_investigation
from ai_agent.orchestrator import run_agent_query
from ai_agent.reports import build_research_report, render_research_report_pdf
from ai_agent.schemas import AgentStructuredResponse, OperationalIntelligenceResponse
from ai_agent.tools import OPERATIONAL_TOOL_NAMES, get_openai_tool_declarations
from backend.app.api.deps import get_current_user, get_optional_user, record_audit_log, require_roles
from backend.app.core.config import get_settings
from backend.app.core.rate_limit import limiter
from backend.app.db.models import AgentConversation, GeneratedReportRecord, User
from backend.app.db.session import get_db
from backend.app.schemas.api import AgentQueryRequest, ResearchReportRequest

router = APIRouter(prefix="/agent", tags=["AI Research Assistant"])
settings = get_settings()


def _persist_generated_report(
    db: Session,
    user: User,
    payload: ResearchReportRequest,
    report: dict,
) -> int:
    rec = GeneratedReportRecord(
        user_id=user.id,
        report_id=str(report.get("report_id", "")),
        report_type=payload.report_type,
        title=str(report.get("title", f"{payload.report_type} Report"))[:240],
        city_id=payload.city_id,
        locality_id=payload.locality_id,
        request_params_json=payload.model_dump(mode="json"),
        payload_json=report,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec.id


@router.post("/query")
@limiter.limit(settings.RATE_LIMIT_AGENT)
def query_agent(
    request: Request,
    payload: AgentQueryRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    if payload.mode == "operational":
        if current_user is None:
            raise HTTPException(status_code=401, detail="Authentication credentials required for Operational Intelligence.")
        if current_user.role not in {"analyst", "admin"}:
            raise HTTPException(
                status_code=403,
                detail=f"Role '{current_user.role}' lacks permission for Operational Intelligence. Required: analyst, admin.",
            )
        ops_res = run_operational_investigation(
            db=db,
            raw_query=payload.query,
            caller_role=current_user.role,
            user_id=current_user.id,
            session_id=payload.session_id,
        )
        record_audit_log(
            db,
            request,
            action="operational_intelligence_query",
            resource="/agent/query?mode=operational",
            user=current_user,
            details=f"type={ops_res.investigation_type} severity={ops_res.severity} llm={ops_res.llm_status}",
        )
        return ops_res

    return run_agent_query(
        db=db,
        raw_query=payload.query,
        user_id=current_user.id if current_user else None,
        session_id=payload.session_id,
    )


@router.post("/operational/investigate", response_model=OperationalIntelligenceResponse)
@limiter.limit(settings.RATE_LIMIT_AGENT)
def investigate_operations(
    request: Request,
    payload: AgentQueryRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("analyst", "admin")),
):
    ops_res = run_operational_investigation(
        db=db,
        raw_query=payload.query,
        caller_role=current_user.role,
        user_id=current_user.id,
        session_id=payload.session_id,
    )
    record_audit_log(
        db,
        request,
        action="operational_intelligence_investigation",
        resource="/agent/operational/investigate",
        user=current_user,
        details=f"type={ops_res.investigation_type} severity={ops_res.severity} tools={len(ops_res.tools_executed)}",
    )
    return ops_res


@router.get("/operational/tools")
def list_operational_tools(_: User = Depends(require_roles("analyst", "admin"))):
    tools = [
        {
            "name": decl["function"]["name"],
            "description": decl["function"]["description"],
            "parameters": decl["function"]["parameters"],
            "read_only": True,
        }
        for decl in get_openai_tool_declarations(operational_only=True)
    ]
    return {"count": len(tools), "read_only": True, "tools": tools}


@router.get("/tools")
def list_controlled_agent_tools():
    tools = [
        {
            "name": decl["function"]["name"],
            "description": decl["function"]["description"],
            "parameters": decl["function"]["parameters"],
        }
        for decl in get_openai_tool_declarations()
        if decl["function"]["name"] not in OPERATIONAL_TOOL_NAMES
    ]
    return {"count": len(tools), "tools": tools}


@router.get("/sessions/{session_id}")
def get_agent_session(
    session_id: str,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    q = db.query(AgentConversation).filter(AgentConversation.session_id == session_id)
    if current_user is not None:
        q = q.filter((AgentConversation.user_id == current_user.id) | (AgentConversation.user_id.is_(None)))
    else:
        q = q.filter(AgentConversation.user_id.is_(None))
    rows = q.order_by(AgentConversation.id.asc()).all()
    if not rows:
        raise HTTPException(status_code=404, detail="Conversation session not found or inaccessible.")
    return {
        "session_id": session_id,
        "turns": [
            {
                "id": r.id,
                "user_query": r.user_query,
                "response": r.structured_response_json,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    }


@router.get("/history")
def get_agent_history(
    session_id: Optional[str] = Query(default=None, max_length=80),
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    if current_user is None and not session_id:
        # Never expose global anonymous visitor query prompts when no session_id is supplied.
        return {"items": []}

    q = db.query(AgentConversation)
    if session_id:
        q = q.filter(AgentConversation.session_id == session_id)
        if current_user is not None:
            q = q.filter((AgentConversation.user_id == current_user.id) | (AgentConversation.user_id.is_(None)))
        else:
            q = q.filter(AgentConversation.user_id.is_(None))
    else:
        q = q.filter(AgentConversation.user_id == current_user.id)

    rows = q.order_by(desc(AgentConversation.created_at)).limit(limit).all()
    return {
        "items": [
            {
                "id": r.id,
                "session_id": r.session_id,
                "user_query": r.user_query,
                "intent": r.intent,
                "tools_called": r.tools_called_json,
                "data_freshness": r.data_freshness_note,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.post("/reports/generate")
@limiter.limit(settings.RATE_LIMIT_AGENT)
def generate_research_report(
    request: Request,
    payload: ResearchReportRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if payload.report_type == "operational_health" and current_user.role not in {"analyst", "admin"}:
        raise HTTPException(
            status_code=403,
            detail="Operational health reports require Analyst or Admin authorization.",
        )
    try:
        report = build_research_report(db, payload.model_dump(mode="json"), generated_by_email=current_user.email)
        saved_id = _persist_generated_report(db, current_user, payload, report)
        report["saved_record_id"] = saved_id
        record_audit_log(
            db,
            request,
            action="generate_research_report",
            resource=f"/agent/reports/generate:{payload.report_type}",
            user=current_user,
            details=f"report_id={report['report_id']}, record_id={saved_id}",
        )
        return report
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/reports/export-pdf")
@limiter.limit(settings.RATE_LIMIT_AGENT)
def export_research_report_pdf(
    request: Request,
    payload: ResearchReportRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if payload.report_type == "operational_health" and current_user.role not in {"analyst", "admin"}:
        raise HTTPException(
            status_code=403,
            detail="Operational health reports require Analyst or Admin authorization.",
        )
    try:
        report = build_research_report(db, payload.model_dump(mode="json"), generated_by_email=current_user.email)
        _persist_generated_report(db, current_user, payload, report)
        pdf_bytes = render_research_report_pdf(report)
        record_audit_log(
            db,
            request,
            action="export_research_report_pdf",
            resource=f"/agent/reports/export-pdf:{payload.report_type}",
            user=current_user,
            details=f"report_id={report['report_id']}, bytes={len(pdf_bytes)}",
        )
        filename = f"prophecy_{payload.report_type}_{report['report_id']}.pdf"
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
