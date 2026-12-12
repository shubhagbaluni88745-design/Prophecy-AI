"""PROPHECY AI — Central Automation Foundation (Phase A1)."""

from backend.app.automation.engine import AlreadyRunningError, AutomationEngine, automation_engine
from backend.app.automation.workflows import DEFAULT_AUTOMATION_JOBS, WORKFLOW_REGISTRY

__all__ = [
    "AlreadyRunningError",
    "AutomationEngine",
    "DEFAULT_AUTOMATION_JOBS",
    "WORKFLOW_REGISTRY",
    "automation_engine",
]
