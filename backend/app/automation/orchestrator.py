"""
Phase A2 Intelligent Workflow Orchestrator.

Composes existing `AutomationJob` workflows sequentially with explicit dependency graphs,
conditional execution, skipped-step tracking, parent/child execution correlation,
and loop-safe event emission without duplicating `AutomationEngine`.
"""

from datetime import datetime, timezone
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple
import uuid

from sqlalchemy.orm import Session

from backend.app.automation.engine import (
    AlreadyRunningError,
    automation_engine,
    sanitize_payload,
    sanitize_secret_text,
)
from backend.app.automation.events import MAX_EVENT_CHAIN_DEPTH, event_processor
from backend.app.db.models import (
    AutomationExecution,
    AutomationJob,
    AutomationWorkflow,
    AutomationWorkflowRun,
)

DEFAULT_WORKFLOWS: List[Dict[str, Any]] = [
    {
        "workflow_key": "data_intelligence_pipeline",
        "name": "Data Intelligence Pipeline",
        "description": (
            "Sequentially checks external source readiness, evaluates data quality, runs model reliability "
            "drift checks if data is sufficient (without auto-retraining), executes market surveillance, "
            "and emits actionable notifications on real detected conditions."
        ),
        "steps_json": [
            {
                "step_key": "source_health",
                "job_key": "data_source_health_check",
                "depends_on": [],
                "condition": "always",
                "required": True,
            },
            {
                "step_key": "data_quality",
                "job_key": "data_quality_monitoring",
                "depends_on": ["source_health"],
                "condition": "dependency_completed",
                "required": True,
            },
            {
                "step_key": "model_reliability",
                "job_key": "model_reliability_monitoring",
                "depends_on": ["data_quality"],
                "condition": "quality_passed_and_data_present",
                "required": False,
            },
            {
                "step_key": "market_surveillance",
                "job_key": "market_surveillance",
                "depends_on": ["data_quality"],
                "condition": "quality_passed_and_data_present",
                "required": False,
            },
        ],
    },
    {
        "workflow_key": "platform_resilience_sweep",
        "name": "Platform Resilience & Surveillance Sweep",
        "description": (
            "Verifies DB & scheduler health first; skips downstream source checks and market surveillance "
            "if core platform health fails."
        ),
        "steps_json": [
            {
                "step_key": "system_health",
                "job_key": "automated_system_health_check",
                "depends_on": [],
                "condition": "always",
                "required": True,
            },
            {
                "step_key": "source_health",
                "job_key": "data_source_health_check",
                "depends_on": ["system_health"],
                "condition": "dependency_succeeded",
                "required": False,
            },
            {
                "step_key": "market_surveillance",
                "job_key": "market_surveillance",
                "depends_on": ["system_health"],
                "condition": "dependency_succeeded",
                "required": False,
            },
        ],
    },
]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class WorkflowOrchestrator:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._active_workflow_keys: set[str] = set()

    def ensure_default_workflows(self, db: Session) -> int:
        created = 0
        for spec in DEFAULT_WORKFLOWS:
            existing = (
                db.query(AutomationWorkflow)
                .filter(AutomationWorkflow.workflow_key == spec["workflow_key"])
                .first()
            )
            if existing is None:
                db.add(
                    AutomationWorkflow(
                        workflow_key=spec["workflow_key"],
                        name=spec["name"],
                        description=spec["description"],
                        is_enabled=True,
                        steps_json=spec["steps_json"],
                    )
                )
                created += 1
        if created:
            db.commit()
        return created

    def _evaluate_step_condition(
        self,
        step: Dict[str, Any],
        step_map: Dict[str, Dict[str, Any]],
    ) -> Tuple[bool, Optional[str]]:
        deps = step.get("depends_on") or []
        condition = step.get("condition") or "always"

        for dep_key in deps:
            dep_res = step_map.get(dep_key)
            if dep_res is None:
                return False, f"Required dependency '{dep_key}' did not run."
            dep_exec_status = dep_res.get("status")
            if dep_exec_status in {"FAILED", "SKIPPED"}:
                return False, f"Upstream dependency '{dep_key}' ended with status '{dep_exec_status}'."

        if condition == "dependency_succeeded":
            for dep_key in deps:
                if step_map[dep_key].get("status") != "SUCCESS":
                    return False, f"Dependency '{dep_key}' did not succeed."
        elif condition == "quality_passed_and_data_present":
            for dep_key in deps:
                dep_res = step_map[dep_key]
                outcome = dep_res.get("outcome_status")
                if outcome == "INSUFFICIENT_DATA":
                    return False, f"Skipped: dependency '{dep_key}' reported INSUFFICIENT_DATA."
                if dep_res.get("status") != "SUCCESS":
                    return False, f"Skipped: dependency '{dep_key}' did not succeed."

        return True, None

    def run_workflow_by_key(
        self,
        db: Session,
        workflow_key: str,
        *,
        trigger_type: str = "manual",
        user_id: Optional[int] = None,
        correlation_id: Optional[str] = None,
        trigger_event_id: Optional[int] = None,
        loop_depth: int = 0,
        step_overrides: Optional[Dict[str, Callable[[Session, Any], Dict[str, Any]]]] = None,
    ) -> AutomationWorkflowRun:
        self.ensure_default_workflows(db)
        wf = db.query(AutomationWorkflow).filter(AutomationWorkflow.workflow_key == workflow_key).first()
        if wf is None:
            raise ValueError(f"AutomationWorkflow '{workflow_key}' not found.")
        return self.run_workflow(
            db=db,
            workflow_id=wf.id,
            trigger_type=trigger_type,
            user_id=user_id,
            correlation_id=correlation_id,
            trigger_event_id=trigger_event_id,
            loop_depth=loop_depth,
            step_overrides=step_overrides,
        )

    def run_workflow(
        self,
        db: Session,
        workflow_id: int,
        *,
        trigger_type: str = "manual",
        user_id: Optional[int] = None,
        correlation_id: Optional[str] = None,
        trigger_event_id: Optional[int] = None,
        loop_depth: int = 0,
        step_overrides: Optional[Dict[str, Callable[[Session, Any], Dict[str, Any]]]] = None,
    ) -> AutomationWorkflowRun:
        automation_engine.ensure_default_jobs(db)
        self.ensure_default_workflows(db)

        wf = db.query(AutomationWorkflow).filter(AutomationWorkflow.id == workflow_id).first()
        if wf is None:
            raise ValueError(f"AutomationWorkflow id={workflow_id} not found.")
        if not wf.is_enabled and trigger_type != "manual":
            raise ValueError(f"Workflow '{wf.workflow_key}' is disabled.")

        wf_key = wf.workflow_key
        with self._lock:
            if wf_key in self._active_workflow_keys:
                raise AlreadyRunningError(f"Workflow '{wf_key}' is already running.")
            in_flight = (
                db.query(AutomationWorkflowRun)
                .filter(AutomationWorkflowRun.workflow_id == wf.id, AutomationWorkflowRun.status == "RUNNING")
                .first()
            )
            if in_flight is not None:
                raise AlreadyRunningError(f"Workflow '{wf_key}' already has active run #{in_flight.id}.")
            self._active_workflow_keys.add(wf_key)

        try:
            corr_id = correlation_id or f"wf_{wf_key}_{uuid.uuid4().hex[:12]}"
            started_at = _utcnow()
            wf_run = AutomationWorkflowRun(
                workflow_id=wf.id,
                triggered_by_user_id=user_id,
                trigger_type=trigger_type,
                correlation_id=corr_id,
                trigger_event_id=trigger_event_id,
                status="RUNNING",
                step_results_json=[],
                summary_json={},
                started_at=started_at,
            )
            db.add(wf_run)
            wf.last_run_status = "RUNNING"
            db.commit()
            db.refresh(wf_run)

            steps = list(wf.steps_json or [])
            jobs_by_key = {j.job_key: j for j in db.query(AutomationJob).all()}
            step_results: List[Dict[str, Any]] = []
            step_map: Dict[str, Dict[str, Any]] = {}
            required_failed = False
            optional_failed_or_skipped = False
            actionable_findings: List[Dict[str, Any]] = []
            synthetic_only = False

            t0 = time.perf_counter()
            for idx, step in enumerate(steps, start=1):
                step_key = str(step.get("step_key") or f"step_{idx}")
                job_key = str(step.get("job_key"))
                is_required = bool(step.get("required", True))

                should_run, skip_reason = self._evaluate_step_condition(step, step_map)
                if not should_run:
                    optional_failed_or_skipped = True
                    rec = {
                        "step_index": idx,
                        "step_key": step_key,
                        "job_key": job_key,
                        "required": is_required,
                        "depends_on": step.get("depends_on") or [],
                        "status": "SKIPPED",
                        "outcome_status": "SKIPPED",
                        "execution_id": None,
                        "duration_ms": 0.0,
                        "skip_reason": skip_reason,
                    }
                    step_results.append(rec)
                    step_map[step_key] = rec
                    continue

                job_obj = jobs_by_key.get(job_key)
                if job_obj is None:
                    if is_required:
                        required_failed = True
                    else:
                        optional_failed_or_skipped = True
                    rec = {
                        "step_index": idx,
                        "step_key": step_key,
                        "job_key": job_key,
                        "required": is_required,
                        "depends_on": step.get("depends_on") or [],
                        "status": "FAILED",
                        "outcome_status": "FAILED",
                        "execution_id": None,
                        "duration_ms": 0.0,
                        "error_message": f"AutomationJob '{job_key}' not registered.",
                    }
                    step_results.append(rec)
                    step_map[step_key] = rec
                    continue

                override_fn = (step_overrides or {}).get(step_key) or (step_overrides or {}).get(job_key)
                ex = automation_engine.execute_job(
                    db=db,
                    job_id=job_obj.id,
                    trigger_type=trigger_type,
                    user_id=user_id,
                    workflow_override=override_fn,
                    correlation_id=corr_id,
                    parent_workflow_run_id=wf_run.id,
                    trigger_event_id=trigger_event_id,
                    emit_events=False,  # Pipeline emits controlled summary events below to avoid bursts/loops
                    retry_backoff_seconds=0.01 if override_fn is not None else 0.05,
                )
                ex_summary = ex.execution_summary_json or {}
                outcome = ex_summary.get("outcome_status") or ex.execution_status

                if ex.execution_status == "FAILED":
                    if is_required:
                        required_failed = True
                    else:
                        optional_failed_or_skipped = True
                    actionable_findings.append(
                        {
                            "step_key": step_key,
                            "job_key": job_key,
                            "type": "step_failed",
                            "detail": ex.error_message or "Step execution failed.",
                        }
                    )
                elif outcome in {"SUCCESS_WITH_WARNINGS", "UNAVAILABLE_EXTERNAL_SOURCE", "INSUFFICIENT_DATA"}:
                    actionable_findings.append(
                        {
                            "step_key": step_key,
                            "job_key": job_key,
                            "type": outcome,
                            "warnings": ex_summary.get("warnings") or [],
                        }
                    )

                if ex_summary.get("data_availability") in {"SYNTHETIC_DEMO_ONLY", "UNAVAILABLE_EXTERNAL_SOURCE"}:
                    synthetic_only = True

                rec = {
                    "step_index": idx,
                    "step_key": step_key,
                    "job_key": job_key,
                    "job_name": job_obj.job_name,
                    "required": is_required,
                    "depends_on": step.get("depends_on") or [],
                    "status": ex.execution_status,
                    "outcome_status": outcome,
                    "execution_id": ex.id,
                    "duration_ms": ex.duration_ms,
                    "warnings": ex_summary.get("warnings") or [],
                    "error_message": ex.error_message,
                }
                step_results.append(rec)
                step_map[step_key] = rec

            completed_at = _utcnow()
            total_ms = round((time.perf_counter() - t0) * 1000.0, 2)

            if required_failed:
                final_status = "FAILED"
                err_msg = "One or more required pipeline steps failed; dependent downstream steps were skipped."
            elif optional_failed_or_skipped:
                final_status = "PARTIAL_SUCCESS"
                err_msg = None
            else:
                final_status = "SUCCESS"
                err_msg = None

            # Emit bounded, loop-guarded event if actionable conditions were found
            emitted_event_id: Optional[int] = None
            if loop_depth < MAX_EVENT_CHAIN_DEPTH and (required_failed or actionable_findings):
                evt_type = "SYSTEM_HEALTH_DEGRADED" if (wf_key == "platform_resilience_sweep" and required_failed) else (
                    "AUTOMATION_JOB_FAILED" if required_failed else "MARKET_ANOMALY_DETECTED"
                    if any(r.get("job_key") == "market_surveillance" and r.get("status") == "SUCCESS" for r in step_results)
                    else "DATA_QUALITY_DEGRADED"
                )
                ev, _ = event_processor.enqueue_event(
                    db,
                    event_type=evt_type,
                    event_source=f"workflow:{wf_key}",
                    correlation_id=corr_id,
                    idempotency_key=f"wf:{wf_key}:run:{wf_run.id}:{evt_type}",
                    payload={
                        "workflow_key": wf_key,
                        "workflow_run_id": wf_run.id,
                        "status": final_status,
                        "actionable_findings": actionable_findings,
                        "is_synthetic_demo": synthetic_only,
                        "loop_depth": loop_depth + 1,
                        "scope_key": wf_key,
                        "summary": f"Workflow '{wf.name}' finished with status {final_status} ({len(actionable_findings)} finding(s)).",
                    },
                )
                emitted_event_id = ev.id

            wf_run.status = final_status
            wf_run.step_results_json = sanitize_payload(step_results)
            wf_run.completed_at = completed_at
            wf_run.duration_ms = total_ms
            wf_run.error_message = sanitize_secret_text(err_msg) if err_msg else None
            wf_run.summary_json = sanitize_payload(
                {
                    "workflow_key": wf_key,
                    "status": final_status,
                    "total_steps": len(steps),
                    "succeeded_steps": sum(1 for r in step_results if r["status"] == "SUCCESS"),
                    "failed_steps": sum(1 for r in step_results if r["status"] == "FAILED"),
                    "skipped_steps": sum(1 for r in step_results if r["status"] == "SKIPPED"),
                    "actionable_findings_count": len(actionable_findings),
                    "synthetic_data_warning": (
                        "Evaluated cohorts include synthetic demonstration baselines / unavailable external sources."
                        if synthetic_only
                        else None
                    ),
                    "auto_retrain_attempted": False,
                    "auto_promotion_attempted": False,
                    "emitted_event_id": emitted_event_id,
                    "loop_depth": loop_depth,
                }
            )

            wf = db.query(AutomationWorkflow).filter(AutomationWorkflow.id == workflow_id).first()
            wf.last_run_id = wf_run.id
            wf.last_run_status = final_status
            wf.last_run_at = completed_at

            db.commit()
            db.refresh(wf_run)
            return wf_run
        finally:
            with self._lock:
                self._active_workflow_keys.discard(wf_key)


workflow_orchestrator = WorkflowOrchestrator()
