from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from sqlalchemy import desc
from sqlalchemy.orm import Session

from ai_agent.orchestrator import run_agent_query
from ai_agent.reports import build_research_report, render_research_report_pdf
from ai_agent.schemas import AgentStructuredResponse
from ai_agent.tools import get_openai_tool_declarations
from backend.app.api.deps import get_current_user, get_optional_user, record_audit_log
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
        request_params_json=payload.model_dump(),
        payload_json=report,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec.id


@router.post("/query", response_model=AgentStructuredResponse)
@limiter.limit(settings.RATE_LIMIT_AGENT)
def query_agent(
    request: Request,
    payload: AgentQueryRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    return run_agent_query(
        db=db,
        raw_query=payload.query,
        user_id=current_user.id if current_user else None,
        session_id=payload.session_id,
    )


@router.get("/tools")
def list_controlled_agent_tools():
    tools = [
        {
            "name": decl["function"]["name"],
            "description": decl["function"]["description"],
            "parameters": decl["function"]["parameters"],
        }
        for decl in get_openai_tool_declarations()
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
    q = db.query(AgentConversation)
    if session_id:
        q = q.filter(AgentConversation.session_id == session_id)
    if current_user is not None:
        q = q.filter((AgentConversation.user_id == current_user.id) | (AgentConversation.user_id.is_(None)))
    else:
        q = q.filter(AgentConversation.user_id.is_(None))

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
    try:
        report = build_research_report(db, payload.model_dump(), generated_by_email=current_user.email)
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
    try:
        report = build_research_report(db, payload.model_dump(), generated_by_email=current_user.email)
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
