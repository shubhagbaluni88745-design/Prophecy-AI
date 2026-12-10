from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class AgentCitation(BaseModel):
    source: str
    data_origin: str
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
    citations: List[AgentCitation] = Field(default_factory=list)
    data_freshness: str
    model_info: Optional[Dict[str, Any]] = None
    limitations: List[str] = Field(default_factory=list)
    refusal_or_caution: Optional[str] = None
    session_id: str
