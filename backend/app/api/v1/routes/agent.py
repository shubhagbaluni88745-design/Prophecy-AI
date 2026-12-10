from typing import Optional

from fastapi import APIRouter, Depends, Request
from sqlalchemy import desc
from sqlalchemy.orm import Session

from ai_agent.orchestrator import run_agent_query
from ai_agent.schemas import AgentStructuredResponse
from backend.app.api.deps import get_optional_user
from backend.app.core.rate_limit import limiter
from backend.app.core.config import get_settings
from backend.app.db.models import AgentConversation, User
from backend.app.db.session import get_db
from backend.app.schemas.api import AgentQueryRequest

router = APIRouter(prefix="/agent", tags=["AI Research Assistant"])
settings = get_settings()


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


@router.get("/history")
def get_agent_history(db: Session = Depends(get_db)):
    rows = db.query(AgentConversation).order_by(desc(AgentConversation.created_at)).limit(20).all()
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
