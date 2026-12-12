import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertCircle,
  CheckCircle2,
  Clock,
  GitBranch,
  PauseCircle,
  Play,
  Power,
  Radio,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  Terminal,
} from "lucide-react";
import { apiFetch } from "../api/client";
import { Badge } from "../components/Badge";
import { StatCard } from "../components/StatCard";
import type { AuthUser } from "../types/api";

export interface AutomationJobItem {
  id: number;
  job_key: string;
  job_name: string;
  job_type: string;
  description: string;
  is_enabled: boolean;
  status: "SUCCESS" | "RUNNING" | "FAILED" | "DISABLED" | "PENDING" | "SKIPPED";
  schedule_type: string;
  schedule_config: { interval_minutes?: number; cron?: string };
  max_retries: number;
  timeout_seconds: number;
  last_execution_id: number | null;
  last_execution_status: string | null;
  last_execution_at: string | null;
  last_success_at: string | null;
  next_execution_at: string | null;
}

export interface AutomationExecutionItem {
  id: number;
  job_id: number;
  job_key: string | null;
  job_name: string | null;
  triggered_by_user_id: number | null;
  execution_status: "SUCCESS" | "RUNNING" | "FAILED" | "PENDING" | "SKIPPED";
  outcome_status?: string | null;
  warnings?: string[];
  trigger_type: "scheduled" | "manual" | "event";
  correlation_id?: string | null;
  parent_workflow_run_id?: number | null;
  trigger_event_id?: number | null;
  attempt_number: number;
  started_at: string | null;
  completed_at: string | null;
  duration_ms: number | null;
  error_message: string | null;
  execution_summary: Record<string, unknown>;
}

interface AutomationEventItem {
  id: number;
  event_uid: string;
  event_type: string;
  event_source: string;
  correlation_id: string;
  idempotency_key: string;
  payload: Record<string, unknown>;
  processing_status: "PENDING" | "PROCESSING" | "PROCESSED" | "FAILED";
  retry_count: number;
  max_retries: number;
  processed_at: string | null;
  processing_duration_ms: number | null;
  error_details: string | null;
  result_summary: Record<string, unknown>;
  source_execution_id: number | null;
  created_at: string | null;
}

interface EventRuleItem {
  id: number;
  rule_key: string;
  name: string;
  event_type: string;
  severity: "info" | "warning" | "critical";
  is_enabled: boolean;
  cooldown_minutes: number;
  dedup_window_minutes: number;
  action_type: string;
  target_workflow_key: string | null;
  notification_category: string;
  threshold_note: string;
  last_triggered_at: string | null;
}

interface WorkflowDefItem {
  id: number;
  workflow_key: string;
  name: string;
  description: string;
  is_enabled: boolean;
  steps: Array<{
    step_key: string;
    job_key: string;
    depends_on: string[];
    condition: string;
    required: boolean;
  }>;
  last_run_id: number | null;
  last_run_status: string;
  last_run_at: string | null;
}

interface WorkflowRunItem {
  id: number;
  workflow_id: number;
  workflow_key: string | null;
  workflow_name: string | null;
  trigger_type: string;
  correlation_id: string;
  trigger_event_id: number | null;
  status: "RUNNING" | "SUCCESS" | "PARTIAL_SUCCESS" | "FAILED";
  steps: Array<{
    step_index: number;
    step_key: string;
    job_key: string;
    job_name?: string;
    status: string;
    outcome_status?: string;
    execution_id: number | null;
    duration_ms: number;
    skip_reason?: string | null;
    error_message?: string | null;
  }>;
  summary: Record<string, unknown>;
  started_at: string | null;
  completed_at: string | null;
  duration_ms: number | null;
  error_message: string | null;
}

interface EventMetrics {
  pending_event_count: number;
  processing_event_count: number;
  processed_event_count: number;
  failed_event_count: number;
  retried_event_count: number;
  average_processing_ms: number | null;
  oldest_pending_age_seconds: number | null;
  notification_delivery?: {
    persisted_in_app_total: number;
    unread_total: number;
    external_email_delivered_total: number;
    email_delivery_status: string;
  };
}

interface JobsResponse {
  summary: {
    total_jobs: number;
    enabled_jobs: number;
    disabled_jobs: number;
    running_jobs: number;
    successful_executions: number;
    failed_executions: number;
  };
  scheduler: {
    scheduler_enabled: boolean;
    scheduler_mode?: string;
    scheduler_state?: string;
    running: boolean;
    owns_scheduler_lock?: boolean;
    scheduled_job_count: number;
    currently_running_job_keys: string[];
    status_message?: string;
  };
  items: AutomationJobItem[];
}

interface ExecutionsResponse {
  total: number;
  page: number;
  page_size: number;
  items: AutomationExecutionItem[];
}

function statusTone(status: string): "emerald" | "sky" | "rose" | "amber" | "slate" {
  if (status === "SUCCESS" || status === "PROCESSED") return "emerald";
  if (status === "RUNNING" || status === "PROCESSING") return "sky";
  if (status === "FAILED") return "rose";
  if (
    status === "PENDING" ||
    status === "SKIPPED" ||
    status === "PARTIAL_SUCCESS" ||
    status === "SUCCESS_WITH_WARNINGS" ||
    status === "UNAVAILABLE_EXTERNAL_SOURCE" ||
    status === "INSUFFICIENT_DATA"
  ) {
    return "amber";
  }
  return "slate";
}

function schedulerBadgeInfo(scheduler?: JobsResponse["scheduler"]): {
  label: string;
  tone: "emerald" | "sky" | "rose" | "amber" | "slate";
} {
  if (!scheduler) return { label: "SCHEDULER UNKNOWN", tone: "slate" };
  if (scheduler.running) return { label: "SCHEDULER ACTIVE", tone: "emerald" };
  if (!scheduler.scheduler_enabled || scheduler.scheduler_mode === "disabled" || scheduler.scheduler_state === "disabled") {
    return { label: "SCHEDULER DISABLED", tone: "slate" };
  }
  if (scheduler.scheduler_mode === "dedicated" || scheduler.scheduler_state === "delegated_to_dedicated_worker") {
    return { label: "DEDICATED WORKER", tone: "sky" };
  }
  if (scheduler.scheduler_state === "blocked_multi_worker" || scheduler.scheduler_state === "blocked_lock_held") {
    return { label: "SCHEDULER BLOCKED", tone: "rose" };
  }
  return { label: "SCHEDULER PAUSED", tone: "amber" };
}

function formatSchedule(job: AutomationJobItem): string {
  if (job.schedule_type === "cron" && job.schedule_config?.cron) {
    return `Cron: ${job.schedule_config.cron}`;
  }
  const mins = job.schedule_config?.interval_minutes;
  return mins ? `Every ${mins} min` : job.schedule_type;
}

function formatTs(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString();
}

export const AutomationModule: React.FC<{ user: AuthUser | null }> = ({ user }) => {
  const [subTab, setSubTab] = useState<"jobs" | "events" | "workflows">("jobs");

  const [jobsData, setJobsData] = useState<JobsResponse | null>(null);
  const [execsData, setExecsData] = useState<ExecutionsResponse | null>(null);
  const [selectedExec, setSelectedExec] = useState<AutomationExecutionItem | null>(null);
  const [filterJobId, setFilterJobId] = useState<string>("");
  const [filterStatus, setFilterStatus] = useState<string>("");
  const [filterTrigger, setFilterTrigger] = useState<string>("");
  const [page, setPage] = useState<number>(1);
  const [loading, setLoading] = useState<boolean>(true);
  const [busyJobId, setBusyJobId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);

  // Phase A2 Events & Rules State
  const [eventsData, setEventsData] = useState<{
    total: number;
    metrics?: EventMetrics;
    items: AutomationEventItem[];
  } | null>(null);
  const [selectedEvent, setSelectedEvent] = useState<AutomationEventItem | null>(null);
  const [eventStatusFilter, setEventStatusFilter] = useState<string>("");
  const [rules, setRules] = useState<EventRuleItem[]>([]);

  // Phase A2 Orchestrated Workflows State
  const [workflows, setWorkflows] = useState<WorkflowDefItem[]>([]);
  const [workflowRuns, setWorkflowRuns] = useState<WorkflowRunItem[]>([]);
  const [selectedRun, setSelectedRun] = useState<WorkflowRunItem | null>(null);

  const isAdmin = user?.role === "admin";

  const loadAutomation = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const execParams = new URLSearchParams({ page: String(page), page_size: "10" });
      if (filterJobId) execParams.set("job_id", filterJobId);
      if (filterStatus) execParams.set("execution_status", filterStatus);
      if (filterTrigger) execParams.set("trigger_type", filterTrigger);

      const [jobsRes, execRes] = await Promise.all([
        apiFetch<JobsResponse>("/automation/jobs"),
        apiFetch<ExecutionsResponse>(`/automation/executions?${execParams.toString()}`),
      ]);
      setJobsData(jobsRes);
      setExecsData(execRes);
      if (execRes.items.length > 0) {
        setSelectedExec((prev) =>
          prev && execRes.items.some((x) => x.id === prev.id)
            ? execRes.items.find((x) => x.id === prev.id) || execRes.items[0]
            : execRes.items[0]
        );
      } else {
        setSelectedExec(null);
      }

      // Opportunistically fetch A2 events & workflows; gracefully tolerate mocks omitting A2 routes
      const evtParams = new URLSearchParams({ page: "1", page_size: "15" });
      if (eventStatusFilter) evtParams.set("processing_status", eventStatusFilter);

      const [evtRes, rulesRes, wfRes, wfRunRes] = await Promise.all([
        apiFetch<{ total: number; metrics?: EventMetrics; items: AutomationEventItem[] }>(`/automation/events?${evtParams.toString()}`).catch(() => null),
        apiFetch<{ items: EventRuleItem[] }>("/automation/rules").catch(() => null),
        apiFetch<{ items: WorkflowDefItem[] }>("/automation/workflows").catch(() => null),
        apiFetch<{ items: WorkflowRunItem[] }>("/automation/workflows/executions?page=1&page_size=12").catch(() => null),
      ]);
      if (evtRes && Array.isArray(evtRes.items)) {
        setEventsData(evtRes);
        if (evtRes.items.length > 0) {
          setSelectedEvent((prev) =>
            prev && evtRes.items.some((x) => x.id === prev.id)
              ? evtRes.items.find((x) => x.id === prev.id) || evtRes.items[0]
              : evtRes.items[0]
          );
        } else {
          setSelectedEvent(null);
        }
      }
      if (rulesRes && Array.isArray(rulesRes.items)) {
        setRules(rulesRes.items);
      }
      if (wfRes && Array.isArray(wfRes.items)) {
        setWorkflows(wfRes.items);
      }
      if (wfRunRes && Array.isArray(wfRunRes.items)) {
        setWorkflowRuns(wfRunRes.items);
        if (wfRunRes.items.length > 0) {
          setSelectedRun((prev) =>
            prev && wfRunRes.items.some((x) => x.id === prev.id)
              ? wfRunRes.items.find((x) => x.id === prev.id) || wfRunRes.items[0]
              : wfRunRes.items[0]
          );
        }
      }
    } catch (err) {
      setError((err as Error).message || "Failed to load automation engine telemetry.");
    } finally {
      setLoading(false);
    }
  }, [page, filterJobId, filterStatus, filterTrigger, eventStatusFilter]);

  useEffect(() => {
    if (!user) {
      setLoading(false);
      return;
    }
    void loadAutomation();
  }, [user, loadAutomation]);

  const handleManualRun = async (job: AutomationJobItem) => {
    setBusyJobId(job.id);
    setActionMsg(null);
    setError(null);
    try {
      const res = await apiFetch<{ job: AutomationJobItem; execution: AutomationExecutionItem }>(
        `/automation/jobs/${job.id}/run`,
        { method: "POST" }
      );
      setActionMsg(
        `Job '${res.job.job_name}' completed (${res.execution.execution_status}, ${res.execution.duration_ms ?? 0} ms).`
      );
      setSelectedExec(res.execution);
      await loadAutomation();
    } catch (err) {
      setError((err as Error).message || `Failed to run job '${job.job_name}'.`);
    } finally {
      setBusyJobId(null);
    }
  };

  const handleToggleEnabled = async (job: AutomationJobItem) => {
    setBusyJobId(job.id);
    setActionMsg(null);
    setError(null);
    const action = job.is_enabled ? "disable" : "enable";
    try {
      const res = await apiFetch<{ job: AutomationJobItem }>(`/automation/jobs/${job.id}/${action}`, {
        method: "POST",
      });
      setActionMsg(
        `Job '${res.job.job_name}' is now ${res.job.is_enabled ? "ENABLED" : "DISABLED"}.`
      );
      await loadAutomation();
    } catch (err) {
      setError((err as Error).message || `Failed to ${action} job '${job.job_name}'.`);
    } finally {
      setBusyJobId(null);
    }
  };

  const handleRetryEvent = async (ev: AutomationEventItem) => {
    setActionMsg(null);
    setError(null);
    try {
      const res = await apiFetch<{ event: AutomationEventItem }>(`/automation/events/${ev.id}/retry`, {
        method: "POST",
      });
      setActionMsg(`Event #${ev.id} (${ev.event_type}) retry finished with status ${res.event.processing_status}.`);
      setSelectedEvent(res.event);
      await loadAutomation();
    } catch (err) {
      setError((err as Error).message || `Failed to retry event #${ev.id}.`);
    }
  };

  const handleToggleRule = async (rule: EventRuleItem) => {
    setActionMsg(null);
    setError(null);
    try {
      const res = await apiFetch<{ rule: EventRuleItem }>(`/automation/rules/${rule.id}`, {
        method: "PUT",
        body: JSON.stringify({ is_enabled: !rule.is_enabled }),
      });
      setActionMsg(`Rule '${res.rule.name}' is now ${res.rule.is_enabled ? "ENABLED" : "DISABLED"}.`);
      await loadAutomation();
    } catch (err) {
      setError((err as Error).message || `Failed to update rule '${rule.name}'.`);
    }
  };

  const handleRunWorkflow = async (wf: WorkflowDefItem) => {
    setActionMsg(null);
    setError(null);
    try {
      const res = await apiFetch<{ workflow: WorkflowDefItem; run: WorkflowRunItem }>(
        `/automation/workflows/${wf.id}/run`,
        { method: "POST" }
      );
      setActionMsg(`Pipeline '${res.workflow.name}' completed with status ${res.run.status}.`);
      setSelectedRun(res.run);
      await loadAutomation();
    } catch (err) {
      setError((err as Error).message || `Failed to run workflow '${wf.name}'.`);
    }
  };

  if (!user) {
    return (
      <div className="space-y-4">
        <h1 className="text-xl font-semibold text-slate-50">Automation Management (Phase A1 + A2)</h1>
        <div
          role="alert"
          className="p-4 rounded-lg bg-amber-950/30 border border-amber-700/40 text-xs text-amber-200 flex items-start gap-2.5"
        >
          <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5 text-amber-400" />
          <div>
            <div className="font-semibold">Authentication Required</div>
            <p className="mt-1">
              Sign in (top right) to view registered automation workflows, event queues, orchestration pipelines,
              and execution history. Manual triggers and rule changes require an Admin account.
            </p>
          </div>
        </div>
      </div>
    );
  }

  const summary = jobsData?.summary || {
    total_jobs: 0,
    enabled_jobs: 0,
    disabled_jobs: 0,
    running_jobs: 0,
    successful_executions: 0,
    failed_executions: 0,
  };
  const totalPages = Math.max(1, Math.ceil((execsData?.total || 0) / (execsData?.page_size || 10)));
  const evtMetrics = eventsData?.metrics;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-50">Automation Foundation &amp; Workflows</h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Central APScheduler orchestration, transactional event outbox, multi-step pipelines &amp; rule governance
          </p>
        </div>
        <div className="flex items-center gap-2">
          {(() => {
            const sb = schedulerBadgeInfo(jobsData?.scheduler);
            return <Badge label={sb.label} tone={sb.tone} />;
          })()}
          <button
            type="button"
            onClick={() => void loadAutomation()}
            disabled={loading}
            className="px-3 py-1.5 rounded bg-navy-900 border border-slate-700 hover:border-slate-500 text-xs text-slate-200 flex items-center gap-1.5"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh Status
          </button>
        </div>
      </div>

      {/* Phase A2 Sub-Navigation */}
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-800 pb-2 text-xs">
        <button
          type="button"
          onClick={() => setSubTab("jobs")}
          className={`px-3 py-1.5 rounded flex items-center gap-1.5 border ${
            subTab === "jobs"
              ? "bg-teal-500/15 border-teal-500/40 text-teal-200 font-medium"
              : "bg-navy-900 border-slate-800 text-slate-300 hover:border-slate-700"
          }`}
        >
          <Activity className="w-3.5 h-3.5" /> Workflows &amp; Jobs ({summary.total_jobs})
        </button>
        <button
          type="button"
          onClick={() => setSubTab("events")}
          className={`px-3 py-1.5 rounded flex items-center gap-1.5 border ${
            subTab === "events"
              ? "bg-teal-500/15 border-teal-500/40 text-teal-200 font-medium"
              : "bg-navy-900 border-slate-800 text-slate-300 hover:border-slate-700"
          }`}
        >
          <Radio className="w-3.5 h-3.5" /> Event Outbox &amp; Rules ({eventsData?.total ?? 0})
        </button>
        <button
          type="button"
          onClick={() => setSubTab("workflows")}
          className={`px-3 py-1.5 rounded flex items-center gap-1.5 border ${
            subTab === "workflows"
              ? "bg-teal-500/15 border-teal-500/40 text-teal-200 font-medium"
              : "bg-navy-900 border-slate-800 text-slate-300 hover:border-slate-700"
          }`}
        >
          <GitBranch className="w-3.5 h-3.5" /> Orchestration Pipelines ({workflows.length})
        </button>
      </div>

      {jobsData?.scheduler && !jobsData.scheduler.running && jobsData.scheduler.status_message && (
        <div
          role="note"
          className={`p-3 rounded-lg border text-xs flex items-center gap-2 ${
            jobsData.scheduler.scheduler_state === "blocked_multi_worker" ||
            jobsData.scheduler.scheduler_state === "blocked_lock_held"
              ? "bg-rose-950/40 border-rose-700/60 text-rose-200"
              : "bg-slate-900/70 border-slate-700 text-slate-300"
          }`}
        >
          <Clock className="w-4 h-4 shrink-0 text-slate-400" />
          <span>{jobsData.scheduler.status_message}</span>
        </div>
      )}

      {!isAdmin && (
        <div className="p-3 rounded-lg bg-amber-950/30 border border-amber-700/40 text-xs text-amber-200 flex items-center gap-2">
          <ShieldAlert className="w-4 h-4 text-amber-400 shrink-0" />
          <span>
            Signed in as <strong>{user.role}</strong>. Viewing is enabled; sign in as <strong>admin</strong> to
            trigger manual runs, retry failed events, or modify operational rules.
          </span>
        </div>
      )}

      {error && (
        <div role="alert" className="p-3 rounded-lg bg-rose-950/50 border border-rose-700 text-xs text-rose-200 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0 text-rose-400" />
          <span>{error}</span>
        </div>
      )}

      {actionMsg && (
        <div role="status" className="p-3 rounded-lg bg-teal-950/40 border border-teal-700/60 text-xs text-teal-200">
          {actionMsg}
        </div>
      )}

      {/* KPI Strip */}
      <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-6 gap-3">
        <StatCard title="Registered Jobs" value={summary.total_jobs} icon={<Activity className="w-4 h-4" />} />
        <StatCard
          title="Enabled Jobs"
          value={summary.enabled_jobs}
          subtitle={`${summary.disabled_jobs} disabled`}
          icon={<Power className="w-4 h-4" />}
        />
        <StatCard
          title="Disabled Jobs"
          value={summary.disabled_jobs}
          icon={<PauseCircle className="w-4 h-4" />}
        />
        <StatCard
          title="Successful Runs"
          value={summary.successful_executions}
          icon={<CheckCircle2 className="w-4 h-4" />}
        />
        <StatCard
          title="Failed Runs"
          value={summary.failed_executions}
          badge={summary.failed_executions > 0 ? <Badge label="ATTENTION" tone="rose" /> : undefined}
          icon={<AlertCircle className="w-4 h-4" />}
        />
        <StatCard
          title="Running Now"
          value={summary.running_jobs}
          icon={<Clock className="w-4 h-4" />}
        />
      </div>

      {/* TAB 1: JOBS & EXECUTIONS (Phase A1/A1.5 default view) */}
      {subTab === "jobs" && (
        <>
          <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-100">Registered Automation Workflows</h2>
              <span className="text-[11px] text-slate-400">
                No automatic model retraining or synthetic-to-live promotion is performed
              </span>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-800 text-[11px] uppercase tracking-wider text-slate-400">
                    <th className="py-2 pr-3">Workflow</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 pr-3">Schedule</th>
                    <th className="py-2 pr-3">Last Execution</th>
                    <th className="py-2 pr-3">Next Scheduled</th>
                    <th className="py-2 text-right">Controls</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {(jobsData?.items || []).map((job) => {
                    const isBusy = busyJobId === job.id;
                    return (
                      <tr key={job.id} className="hover:bg-navy-950/50">
                        <td className="py-2.5 pr-3 align-top">
                          <div className="font-semibold text-slate-100">{job.job_name}</div>
                          <div className="text-[11px] text-slate-400 max-w-md">{job.description}</div>
                          <div className="text-[10px] font-mono text-slate-500 mt-0.5">
                            key: {job.job_key} • retries: {job.max_retries} • timeout: {job.timeout_seconds}s
                          </div>
                        </td>
                        <td className="py-2.5 pr-3 align-top">
                          <Badge label={job.status} tone={statusTone(job.status)} />
                        </td>
                        <td className="py-2.5 pr-3 align-top font-mono text-slate-300">
                          {formatSchedule(job)}
                        </td>
                        <td className="py-2.5 pr-3 align-top text-slate-300 font-mono text-[11px]">
                          <div>Last: {formatTs(job.last_execution_at)}</div>
                          <div className="text-slate-500">Success: {formatTs(job.last_success_at)}</div>
                        </td>
                        <td className="py-2.5 pr-3 align-top text-slate-300 font-mono text-[11px]">
                          {job.is_enabled ? formatTs(job.next_execution_at) : "Paused (Disabled)"}
                        </td>
                        <td className="py-2.5 align-top text-right">
                          <div className="inline-flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => void handleManualRun(job)}
                              disabled={!isAdmin || isBusy || job.status === "RUNNING"}
                              aria-label={`Run ${job.job_name}`}
                              className="px-2.5 py-1 rounded bg-teal-600/20 border border-teal-500/40 hover:bg-teal-600/30 disabled:opacity-40 text-teal-200 font-medium inline-flex items-center gap-1"
                            >
                              <Play className="w-3 h-3" /> Run
                            </button>
                            <button
                              type="button"
                              onClick={() => void handleToggleEnabled(job)}
                              disabled={!isAdmin || isBusy}
                              aria-label={`${job.is_enabled ? "Disable" : "Enable"} ${job.job_name}`}
                              className="px-2.5 py-1 rounded bg-navy-950 border border-slate-700 hover:border-slate-500 disabled:opacity-40 text-slate-200"
                            >
                              {job.is_enabled ? "Disable" : "Enable"}
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            <div className="lg:col-span-7 bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-slate-100">Execution History</h2>
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <select
                    aria-label="Filter executions by job"
                    value={filterJobId}
                    onChange={(e) => {
                      setFilterJobId(e.target.value);
                      setPage(1);
                    }}
                    className="bg-navy-950 border border-slate-700 rounded px-2 py-1 text-slate-200"
                  >
                    <option value="">All Workflows</option>
                    {(jobsData?.items || []).map((j) => (
                      <option key={j.id} value={String(j.id)}>
                        {j.job_name}
                      </option>
                    ))}
                  </select>

                  <select
                    aria-label="Filter executions by status"
                    value={filterStatus}
                    onChange={(e) => {
                      setFilterStatus(e.target.value);
                      setPage(1);
                    }}
                    className="bg-navy-950 border border-slate-700 rounded px-2 py-1 text-slate-200"
                  >
                    <option value="">All Statuses</option>
                    <option value="SUCCESS">SUCCESS</option>
                    <option value="FAILED">FAILED</option>
                    <option value="SKIPPED">SKIPPED</option>
                    <option value="RUNNING">RUNNING</option>
                    <option value="PENDING">PENDING</option>
                  </select>

                  <select
                    aria-label="Filter executions by trigger"
                    value={filterTrigger}
                    onChange={(e) => {
                      setFilterTrigger(e.target.value);
                      setPage(1);
                    }}
                    className="bg-navy-950 border border-slate-700 rounded px-2 py-1 text-slate-200"
                  >
                    <option value="">All Triggers</option>
                    <option value="scheduled">Scheduled</option>
                    <option value="manual">Manual</option>
                    <option value="event">Event</option>
                  </select>
                </div>
              </div>

              {!execsData || execsData.items.length === 0 ? (
                <div className="text-xs text-slate-400 text-center py-8 border border-dashed border-slate-800 rounded">
                  No execution history recorded yet. Trigger a workflow or wait for a scheduled tick.
                </div>
              ) : (
                <div className="space-y-2">
                  {execsData.items.map((ex) => (
                    <button
                      key={ex.id}
                      type="button"
                      onClick={() => setSelectedExec(ex)}
                      className={`w-full text-left p-2.5 rounded border text-xs transition ${
                        selectedExec?.id === ex.id
                          ? "bg-teal-500/10 border-teal-500/60"
                          : "bg-navy-950/60 border-slate-800 hover:border-slate-700"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-slate-100">
                          #{ex.id} • {ex.job_name || `Job #${ex.job_id}`}
                        </span>
                        <div className="flex items-center gap-1.5">
                          {ex.parent_workflow_run_id && (
                            <Badge label={`PIPELINE #${ex.parent_workflow_run_id}`} tone="sky" />
                          )}
                          <Badge label={ex.trigger_type.toUpperCase()} tone="slate" />
                          <Badge label={ex.execution_status} tone={statusTone(ex.execution_status)} />
                        </div>
                      </div>
                      <div className="flex items-center justify-between text-[11px] text-slate-400 mt-1 font-mono">
                        <span>{formatTs(ex.started_at)} • Attempt {ex.attempt_number}</span>
                        <span>{ex.duration_ms != null ? `${ex.duration_ms} ms` : "—"}</span>
                      </div>
                    </button>
                  ))}
                </div>
              )}

              {execsData && execsData.total > execsData.page_size && (
                <div className="flex items-center justify-between text-xs text-slate-400 pt-2 border-t border-slate-800">
                  <span>
                    Page {execsData.page} of {totalPages} ({execsData.total} records)
                  </span>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={page <= 1}
                      onClick={() => setPage((p) => Math.max(1, p - 1))}
                      className="px-2 py-1 rounded bg-navy-950 border border-slate-700 disabled:opacity-40"
                    >
                      Prev
                    </button>
                    <button
                      type="button"
                      disabled={page >= totalPages}
                      onClick={() => setPage((p) => p + 1)}
                      className="px-2 py-1 rounded bg-navy-950 border border-slate-700 disabled:opacity-40"
                    >
                      Next
                    </button>
                  </div>
                </div>
              )}
            </div>

            <div className="lg:col-span-5 bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3 text-xs">
              <h2 className="text-sm font-semibold text-slate-100 flex items-center gap-1.5">
                <Terminal className="w-4 h-4 text-teal-400" /> Execution Inspector
              </h2>
              {!selectedExec ? (
                <div className="text-slate-400">Select an execution row to inspect summary metrics and error diagnostics.</div>
              ) : (
                <div className="space-y-3">
                  <div className="p-2.5 rounded bg-navy-950 border border-slate-800 space-y-1">
                    <div className="flex flex-wrap items-center justify-between gap-1.5">
                      <span className="font-semibold text-slate-100">
                        Execution #{selectedExec.id} ({selectedExec.job_name})
                      </span>
                      <div className="flex items-center gap-1.5">
                        {selectedExec.outcome_status && selectedExec.outcome_status !== selectedExec.execution_status && (
                          <Badge label={selectedExec.outcome_status} tone={statusTone(selectedExec.outcome_status)} />
                        )}
                        <Badge label={selectedExec.execution_status} tone={statusTone(selectedExec.execution_status)} />
                      </div>
                    </div>
                    <div className="text-[11px] text-slate-400 font-mono">
                      Trigger: {selectedExec.trigger_type} • Attempt #{selectedExec.attempt_number} • Duration:{" "}
                      {selectedExec.duration_ms ?? 0} ms
                    </div>
                    <div className="text-[11px] text-slate-500 font-mono">
                      Started: {formatTs(selectedExec.started_at)} | Completed: {formatTs(selectedExec.completed_at)}
                    </div>
                    {selectedExec.correlation_id && (
                      <div className="text-[11px] text-slate-500 font-mono">
                        Correlation: {selectedExec.correlation_id}
                      </div>
                    )}
                  </div>

                  {selectedExec.warnings && selectedExec.warnings.length > 0 && (
                    <div role="note" className="p-2.5 rounded bg-amber-950/30 border border-amber-700/50 text-amber-200 space-y-1">
                      <div className="font-semibold text-[11px] uppercase tracking-wider">Outcome Warnings &amp; Data Limitations</div>
                      <ul className="list-disc pl-4 space-y-0.5 text-[11px]">
                        {selectedExec.warnings.map((w, idx) => (
                          <li key={idx}>{w}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {selectedExec.error_message && (
                    <div role="alert" className="p-2.5 rounded bg-rose-950/40 border border-rose-700/60 text-rose-200 space-y-1">
                      <div className="font-semibold text-[11px] uppercase tracking-wider">Error Diagnostics</div>
                      <div className="font-mono text-[11px] break-words">{selectedExec.error_message}</div>
                    </div>
                  )}

                  <div>
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-1">
                      Execution Summary Payload
                    </div>
                    <pre className="p-2.5 rounded bg-navy-950 border border-slate-800 text-[11px] text-slate-200 overflow-x-auto max-h-72">
                      {JSON.stringify(selectedExec.execution_summary || {}, null, 2)}
                    </pre>
                  </div>
                </div>
              )}
            </div>
          </div>
        </>
      )}

      {/* TAB 2: EVENT OUTBOX & CONTROLLED RULES */}
      {subTab === "events" && (
        <div className="space-y-4">
          {evtMetrics && (
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 text-xs">
              <StatCard title="Pending Events" value={evtMetrics.pending_event_count} />
              <StatCard title="Processed Events" value={evtMetrics.processed_event_count} />
              <StatCard title="Failed Events" value={evtMetrics.failed_event_count} />
              <StatCard title="Retried Events" value={evtMetrics.retried_event_count} />
              <StatCard
                title="Avg Processing"
                value={evtMetrics.average_processing_ms != null ? `${evtMetrics.average_processing_ms} ms` : "—"}
              />
              <StatCard
                title="Oldest Pending"
                value={evtMetrics.oldest_pending_age_seconds != null ? `${evtMetrics.oldest_pending_age_seconds}s` : "0s"}
              />
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            <div className="lg:col-span-7 bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-slate-100">Transactional Event Queue</h2>
                <select
                  aria-label="Filter events by status"
                  value={eventStatusFilter}
                  onChange={(e) => setEventStatusFilter(e.target.value)}
                  className="bg-navy-950 border border-slate-700 rounded px-2 py-1 text-slate-200"
                >
                  <option value="">All Event Statuses</option>
                  <option value="PENDING">PENDING</option>
                  <option value="PROCESSING">PROCESSING</option>
                  <option value="PROCESSED">PROCESSED</option>
                  <option value="FAILED">FAILED</option>
                </select>
              </div>

              {!eventsData || eventsData.items.length === 0 ? (
                <div className="text-slate-400 py-8 text-center border border-dashed border-slate-800 rounded">
                  No automation events emitted yet. Run a workflow or job to observe condition-backed events.
                </div>
              ) : (
                <div className="space-y-2">
                  {eventsData.items.map((ev) => (
                    <div
                      key={ev.id}
                      onClick={() => setSelectedEvent(ev)}
                      className={`p-2.5 rounded border cursor-pointer transition ${
                        selectedEvent?.id === ev.id
                          ? "bg-teal-500/10 border-teal-500/60"
                          : "bg-navy-950/60 border-slate-800 hover:border-slate-700"
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-slate-100">
                          #{ev.id} • {ev.event_type}
                        </span>
                        <div className="flex items-center gap-1.5">
                          <Badge label={ev.processing_status} tone={statusTone(ev.processing_status)} />
                          {(ev.processing_status === "FAILED" || ev.processing_status === "PENDING") && isAdmin && (
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                void handleRetryEvent(ev);
                              }}
                              aria-label={`Retry Event #${ev.id}`}
                              className="px-2 py-0.5 rounded bg-amber-500/15 border border-amber-500/40 text-amber-200 inline-flex items-center gap-1"
                            >
                              <RotateCcw className="w-3 h-3" /> Retry
                            </button>
                          )}
                        </div>
                      </div>
                      <div className="text-[11px] text-slate-400 font-mono mt-1 flex justify-between">
                        <span>{ev.event_source} • corr: {ev.correlation_id}</span>
                        <span>retries: {ev.retry_count}/{ev.max_retries}</span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="lg:col-span-5 bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3 text-xs">
              <h2 className="text-sm font-semibold text-slate-100">Event Diagnostics &amp; Delivery Status</h2>
              {!selectedEvent ? (
                <div className="text-slate-400">Select an event to inspect payload, delivery separation, and retry errors.</div>
              ) : (
                <div className="space-y-3">
                  <div className="p-2.5 rounded bg-navy-950 border border-slate-800 space-y-1 font-mono text-[11px]">
                    <div className="text-slate-100 font-semibold">{selectedEvent.event_type} ({selectedEvent.event_uid})</div>
                    <div className="text-slate-400">Idempotency: {selectedEvent.idempotency_key}</div>
                    <div className="text-slate-400">
                      Created: {formatTs(selectedEvent.created_at)} | Processed: {formatTs(selectedEvent.processed_at)}
                    </div>
                  </div>
                  {selectedEvent.error_details && (
                    <div role="alert" className="p-2.5 rounded bg-rose-950/40 border border-rose-700/60 text-rose-200 font-mono text-[11px]">
                      {selectedEvent.error_details}
                    </div>
                  )}
                  <pre className="p-2.5 rounded bg-navy-950 border border-slate-800 text-[11px] text-slate-200 overflow-x-auto max-h-60">
                    {JSON.stringify(
                      { payload: selectedEvent.payload, result_summary: selectedEvent.result_summary },
                      null,
                      2
                    )}
                  </pre>
                </div>
              )}
            </div>
          </div>

          <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3 text-xs">
            <h2 className="text-sm font-semibold text-slate-100">Controlled Event Rules &amp; Cooldown Thresholds</h2>
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-800 text-[11px] uppercase text-slate-400">
                    <th className="py-2 pr-3">Rule</th>
                    <th className="py-2 pr-3">Event Type</th>
                    <th className="py-2 pr-3">Severity</th>
                    <th className="py-2 pr-3">Cooldown / Dedup</th>
                    <th className="py-2 pr-3">Action</th>
                    <th className="py-2 text-right">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {rules.map((r) => (
                    <tr key={r.id}>
                      <td className="py-2 pr-3">
                        <div className="font-medium text-slate-100">{r.name}</div>
                        <div className="text-[11px] text-slate-400 max-w-md">{r.threshold_note}</div>
                      </td>
                      <td className="py-2 pr-3 font-mono text-[11px] text-slate-300">{r.event_type}</td>
                      <td className="py-2 pr-3"><Badge label={r.severity.toUpperCase()} tone={r.severity === "critical" ? "rose" : r.severity === "warning" ? "amber" : "slate"} /></td>
                      <td className="py-2 pr-3 font-mono text-[11px] text-slate-300">{r.cooldown_minutes}m / {r.dedup_window_minutes}m</td>
                      <td className="py-2 pr-3 text-slate-300">{r.action_type}</td>
                      <td className="py-2 text-right">
                        <button
                          type="button"
                          disabled={!isAdmin}
                          onClick={() => void handleToggleRule(r)}
                          className="px-2 py-1 rounded bg-navy-950 border border-slate-700 disabled:opacity-40 text-slate-200"
                        >
                          {r.is_enabled ? "Enabled" : "Disabled"}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 3: MULTI-STEP ORCHESTRATION PIPELINES */}
      {subTab === "workflows" && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
            {workflows.map((wf) => (
              <div key={wf.id} className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="text-sm font-semibold text-slate-100">{wf.name}</div>
                    <p className="text-slate-400 mt-0.5">{wf.description}</p>
                  </div>
                  <Badge label={wf.last_run_status} tone={statusTone(wf.last_run_status)} />
                </div>
                <div className="space-y-1">
                  {wf.steps.map((s, idx) => (
                    <div key={s.step_key} className="p-2 rounded bg-navy-950/70 border border-slate-800 flex items-center justify-between font-mono text-[11px]">
                      <span>
                        {idx + 1}. {s.job_key} ({s.condition})
                      </span>
                      <span className="text-slate-400">
                        {s.depends_on.length > 0 ? `after: ${s.depends_on.join(",")}` : "root"}
                      </span>
                    </div>
                  ))}
                </div>
                <div className="flex items-center justify-between pt-1">
                  <span className="text-[11px] text-slate-500">Last run: {formatTs(wf.last_run_at)}</span>
                  <button
                    type="button"
                    disabled={!isAdmin || wf.last_run_status === "RUNNING"}
                    onClick={() => void handleRunWorkflow(wf)}
                    aria-label={`Run Pipeline ${wf.name}`}
                    className="px-3 py-1.5 rounded bg-teal-600/20 border border-teal-500/40 hover:bg-teal-600/30 disabled:opacity-40 text-teal-200 font-medium inline-flex items-center gap-1"
                  >
                    <Play className="w-3.5 h-3.5" /> Run Pipeline
                  </button>
                </div>
              </div>
            ))}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 text-xs">
            <div className="lg:col-span-6 bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-2">
              <h2 className="text-sm font-semibold text-slate-100">Workflow Run History</h2>
              {workflowRuns.length === 0 ? (
                <div className="text-slate-400 py-6 text-center border border-dashed border-slate-800 rounded">
                  No orchestrated pipeline runs recorded yet.
                </div>
              ) : (
                workflowRuns.map((run) => (
                  <button
                    key={run.id}
                    type="button"
                    onClick={() => setSelectedRun(run)}
                    className={`w-full text-left p-2.5 rounded border ${
                      selectedRun?.id === run.id
                        ? "bg-teal-500/10 border-teal-500/60"
                        : "bg-navy-950/60 border-slate-800 hover:border-slate-700"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-slate-100">Run #{run.id} • {run.workflow_name}</span>
                      <Badge label={run.status} tone={statusTone(run.status)} />
                    </div>
                    <div className="text-[11px] text-slate-400 font-mono mt-1 flex justify-between">
                      <span>corr: {run.correlation_id}</span>
                      <span>{run.duration_ms ?? 0} ms</span>
                    </div>
                  </button>
                ))
              )}
            </div>

            <div className="lg:col-span-6 bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3">
              <h2 className="text-sm font-semibold text-slate-100">Parent / Child Step Breakdown</h2>
              {!selectedRun ? (
                <div className="text-slate-400">Select a pipeline run to inspect dependent step executions and skipped tasks.</div>
              ) : (
                <div className="space-y-2">
                  {selectedRun.steps.map((step) => (
                    <div key={step.step_key} className="p-2.5 rounded bg-navy-950 border border-slate-800 space-y-1">
                      <div className="flex items-center justify-between">
                        <span className="font-medium text-slate-100">
                          Step {step.step_index}: {step.job_name || step.job_key}
                        </span>
                        <div className="flex items-center gap-1.5">
                          {step.execution_id && <Badge label={`EXEC #${step.execution_id}`} tone="slate" />}
                          <Badge label={step.status} tone={statusTone(step.status)} />
                        </div>
                      </div>
                      {step.skip_reason && <div className="text-[11px] text-amber-300">{step.skip_reason}</div>}
                      {step.error_message && <div className="text-[11px] text-rose-300 font-mono">{step.error_message}</div>}
                    </div>
                  ))}
                  {Boolean(selectedRun.summary?.synthetic_data_warning) && (
                    <div className="p-2 rounded bg-amber-950/30 border border-amber-700/40 text-amber-200 text-[11px]">
                      {String(selectedRun.summary.synthetic_data_warning)}
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
