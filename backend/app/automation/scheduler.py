"""
Dedicated Single-Owner Automation Scheduler Process (Phase A1.5).

Use this entrypoint when deploying PROPHECY AI with multiple FastAPI/Uvicorn workers:
  - API workers run with `AUTOMATION_SCHEDULER_MODE=dedicated` (API-only; no in-process APScheduler).
  - Exactly ONE dedicated scheduler process executes:
      python -m backend.app.automation.scheduler

APScheduler 3.x is NOT safe across multiple concurrent scheduler processes sharing a DB.
This runner acquires `SchedulerOwnershipLock` (OS lock + optional PostgreSQL advisory lock)
before starting APScheduler and shuts down cleanly on SIGINT/SIGTERM.
"""

import signal
import sys
import threading
import time
from typing import Optional

from backend.app.automation.engine import AutomationEngine
from backend.app.core.config import get_settings, validate_runtime_security
from backend.app.core.logging import logger
from backend.app.db.session import SessionLocal


def run_dedicated_scheduler(stop_event: Optional[threading.Event] = None, poll_seconds: float = 1.0) -> int:
    settings = get_settings()
    for warning in validate_runtime_security(settings):
        logger.warning(warning)

    if not settings.ENABLE_SCHEDULER:
        logger.info("Dedicated automation scheduler exited cleanly: ENABLE_SCHEDULER=False.")
        return 0

    stopper = stop_event or threading.Event()
    engine = AutomationEngine()
    engine.start(
        session_factory=SessionLocal,
        force_enable_scheduler=True,
        scheduler_role="dedicated",
        acquire_owner_lock=True,
    )
    status_snap = engine.get_scheduler_status()
    if not status_snap["running"]:
        logger.error(f"Dedicated scheduler refused to start: {status_snap['status_message']}")
        engine.shutdown(wait_seconds=0.2)
        return 2

    def _handle_signal(signum, frame):
        logger.info(f"Dedicated automation scheduler received signal {signum}; shutting down.")
        stopper.set()

    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGINT, _handle_signal)
        signal.signal(signal.SIGTERM, _handle_signal)

    logger.info(
        "Dedicated automation scheduler active",
        extra={"extra_data": {"scheduled_job_count": status_snap["scheduled_job_count"]}},
    )
    try:
        while not stopper.wait(timeout=poll_seconds):
            pass
    finally:
        engine.shutdown(wait_seconds=2.0)
    return 0


if __name__ == "__main__":
    sys.exit(run_dedicated_scheduler())
