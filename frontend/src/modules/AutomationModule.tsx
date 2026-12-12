import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertCircle,
  CheckCircle2,
  Clock,
  PauseCircle,
  Play,
  Power,
  RefreshCw,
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
  trigger_type: "scheduled" | "manual";
  attempt_number: number;
  started_at: string | null;
  completed_at: string | null;
  duration_ms: number | null;
  error_message: string | null;
  execution_summary: Record<string, unknown>;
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
  if (status === "SUCCESS") return "emerald";
  if (status === "RUNNING") return "sky";
  if (status === "FAILED") return "rose";
  if (status === "PENDING" || status === "SKIPPED" || status === "SUCCESS_WITH_WARNINGS") return "amber";
  if (status === "UNAVAILABLE_EXTERNAL_SOURCE" || status === "INSUFFICIENT_DATA") return "amber";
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
    } catch (err) {
      setError((err as Error).message || "Failed to load automation engine telemetry.");
    } finally {
      setLoading(false);
    }
  }, [page, filterJobId, filterStatus, filterTrigger]);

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

  if (!user) {
    return (
      <div className="space-y-4">
        <h1 className="text-xl font-semibold text-slate-50">Automation Management (Phase A1)</h1>
        <div
          role="alert"
          className="p-4 rounded-lg bg-amber-950/30 border border-amber-700/40 text-xs text-amber-200 flex items-start gap-2.5"
        >
          <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5 text-amber-400" />
          <div>
            <div className="font-semibold">Authentication Required</div>
            <p className="mt-1">
              Sign in (top right) to view registered automation workflows and execution history. Manual job triggers
              and schedule enable/disable controls require an Admin account.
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

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-50">Automation Foundation &amp; Workflows</h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Central APScheduler orchestration connecting Source Health, Data Quality, Model Drift, Market Surveillance &amp; System Health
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
            trigger manual runs or enable/disable scheduled workflows.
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
          badge={
            summary.failed_executions > 0 ? <Badge label="ATTENTION" tone="rose" /> : undefined
          }
          icon={<AlertCircle className="w-4 h-4" />}
        />
        <StatCard
          title="Running Now"
          value={summary.running_jobs}
          icon={<Clock className="w-4 h-4" />}
        />
      </div>

      {/* Registered Jobs Registry */}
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

      {/* Execution History & Details */}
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

        {/* Execution Details & Error Panel */}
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
    </div>
  );
};
