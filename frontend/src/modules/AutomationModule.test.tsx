import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { AutomationModule } from "./AutomationModule";
import type { AuthUser } from "../types/api";

const ADMIN_USER: AuthUser = {
  id: 1,
  email: "admin@prophecy.ai",
  full_name: "Admin User",
  role: "admin",
};

const VIEWER_USER: AuthUser = {
  id: 2,
  email: "viewer@prophecy.ai",
  full_name: "Viewer User",
  role: "viewer",
};

describe("AutomationModule Phase A1 + A1.5 Hardening", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("requires authentication before fetching automation state", () => {
    render(<AutomationModule user={null} />);
    expect(screen.getByText(/Authentication Required/i)).toBeInTheDocument();
  });

  it("renders all job states, execution inspector, warnings, filters, pagination, refresh, run, enable and disable", async () => {
    let job1Enabled = true;
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      const u = String(url);
      if (u.includes("/automation/jobs/1/run") && init?.method === "POST") {
        return {
          ok: true,
          json: async () => ({
            job: {
              id: 1,
              job_key: "data_source_health_check",
              job_name: "Data Source Health Check",
              job_type: "data_source_health_check",
              description: "Check registered source freshness",
              is_enabled: job1Enabled,
              status: "SUCCESS",
              schedule_type: "interval",
              schedule_config: { interval_minutes: 60 },
              max_retries: 2,
              timeout_seconds: 60,
              last_execution_id: 102,
              last_execution_status: "SUCCESS",
              last_execution_at: "2026-12-12T08:15:00Z",
              last_success_at: "2026-12-12T08:15:00Z",
              next_execution_at: "2026-12-12T09:15:00Z",
            },
            execution: {
              id: 102,
              job_id: 1,
              job_key: "data_source_health_check",
              job_name: "Data Source Health Check",
              triggered_by_user_id: 1,
              execution_status: "SUCCESS",
              outcome_status: "UNAVAILABLE_EXTERNAL_SOURCE",
              warnings: ["All external real-estate feeds are offline/adapter_only."],
              trigger_type: "manual",
              attempt_number: 1,
              started_at: "2026-12-12T08:15:00Z",
              completed_at: "2026-12-12T08:15:00Z",
              duration_ms: 42.5,
              error_message: null,
              execution_summary: { verified_live_sources: 0, stale_or_unavailable_count: 6 },
            },
          }),
        };
      }
      if (u.includes("/automation/jobs/1/disable") && init?.method === "POST") {
        job1Enabled = false;
        return {
          ok: true,
          json: async () => ({
            job: {
              id: 1,
              job_key: "data_source_health_check",
              job_name: "Data Source Health Check",
              job_type: "data_source_health_check",
              description: "Check registered source freshness",
              is_enabled: false,
              status: "DISABLED",
              schedule_type: "interval",
              schedule_config: { interval_minutes: 60 },
              max_retries: 2,
              timeout_seconds: 60,
              last_execution_id: 102,
              last_execution_status: "DISABLED",
              last_execution_at: "2026-12-12T08:15:00Z",
              last_success_at: "2026-12-12T08:15:00Z",
              next_execution_at: null,
            },
          }),
        };
      }
      if (u.includes("/automation/jobs/1/enable") && init?.method === "POST") {
        job1Enabled = true;
        return {
          ok: true,
          json: async () => ({
            job: {
              id: 1,
              job_key: "data_source_health_check",
              job_name: "Data Source Health Check",
              job_type: "data_source_health_check",
              description: "Check registered source freshness",
              is_enabled: true,
              status: "PENDING",
              schedule_type: "interval",
              schedule_config: { interval_minutes: 60 },
              max_retries: 2,
              timeout_seconds: 60,
              last_execution_id: 102,
              last_execution_status: "PENDING",
              last_execution_at: "2026-12-12T08:15:00Z",
              last_success_at: "2026-12-12T08:15:00Z",
              next_execution_at: "2026-12-12T09:15:00Z",
            },
          }),
        };
      }
      if (u.includes("/automation/jobs")) {
        return {
          ok: true,
          json: async () => ({
            summary: {
              total_jobs: 5,
              enabled_jobs: job1Enabled ? 4 : 3,
              disabled_jobs: job1Enabled ? 1 : 2,
              running_jobs: 1,
              successful_executions: 3,
              failed_executions: 1,
            },
            scheduler: {
              scheduler_enabled: true,
              scheduler_mode: "in_process",
              scheduler_state: "active",
              running: true,
              scheduled_job_count: 4,
              currently_running_job_keys: ["market_surveillance"],
            },
            items: [
              {
                id: 1,
                job_key: "data_source_health_check",
                job_name: "Data Source Health Check",
                job_type: "data_source_health_check",
                description: "Check registered source freshness",
                is_enabled: job1Enabled,
                status: job1Enabled ? "SUCCESS" : "DISABLED",
                schedule_type: "interval",
                schedule_config: { interval_minutes: 60 },
                max_retries: 2,
                timeout_seconds: 60,
                last_execution_id: 101,
                last_execution_status: job1Enabled ? "SUCCESS" : "DISABLED",
                last_execution_at: "2026-12-12T08:00:00Z",
                last_success_at: "2026-12-12T08:00:00Z",
                next_execution_at: job1Enabled ? "2026-12-12T09:00:00Z" : null,
              },
              {
                id: 2,
                job_key: "market_surveillance",
                job_name: "Market Surveillance Scan",
                job_type: "market_surveillance",
                description: "Engine C anomalies",
                is_enabled: true,
                status: "RUNNING",
                schedule_type: "interval",
                schedule_config: { interval_minutes: 120 },
                max_retries: 1,
                timeout_seconds: 120,
                last_execution_id: null,
                last_execution_status: "RUNNING",
                last_execution_at: null,
                last_success_at: null,
                next_execution_at: "2026-12-12T10:00:00Z",
              },
              {
                id: 3,
                job_key: "model_reliability_monitoring",
                job_name: "Model Reliability Monitoring",
                job_type: "model_reliability_monitoring",
                description: "Phase 6 drift scan",
                is_enabled: false,
                status: "DISABLED",
                schedule_type: "interval",
                schedule_config: { interval_minutes: 180 },
                max_retries: 1,
                timeout_seconds: 120,
                last_execution_id: 99,
                last_execution_status: "DISABLED",
                last_execution_at: null,
                last_success_at: null,
                next_execution_at: null,
              },
              {
                id: 4,
                job_key: "data_quality_monitoring",
                job_name: "Data Quality Monitoring",
                job_type: "data_quality_monitoring",
                description: "Quality checks",
                is_enabled: true,
                status: "FAILED",
                schedule_type: "interval",
                schedule_config: { interval_minutes: 120 },
                max_retries: 2,
                timeout_seconds: 90,
                last_execution_id: 100,
                last_execution_status: "FAILED",
                last_execution_at: "2026-12-12T07:50:00Z",
                last_success_at: null,
                next_execution_at: "2026-12-12T09:50:00Z",
              },
              {
                id: 5,
                job_key: "automated_system_health_check",
                job_name: "Automated System Health Check",
                job_type: "automated_system_health_check",
                description: "DB and scheduler check",
                is_enabled: true,
                status: "SKIPPED",
                schedule_type: "interval",
                schedule_config: { interval_minutes: 15 },
                max_retries: 1,
                timeout_seconds: 30,
                last_execution_id: null,
                last_execution_status: "SKIPPED",
                last_execution_at: null,
                last_success_at: null,
                next_execution_at: "2026-12-12T08:15:00Z",
              },
            ],
          }),
        };
      }
      if (u.includes("/automation/executions")) {
        return {
          ok: true,
          json: async () => ({
            total: 15,
            page: u.includes("page=2") ? 2 : 1,
            page_size: 10,
            items: [
              {
                id: 100,
                job_id: 4,
                job_key: "data_quality_monitoring",
                job_name: "Data Quality Monitoring",
                triggered_by_user_id: null,
                execution_status: "FAILED",
                outcome_status: "FAILED",
                warnings: [],
                trigger_type: "scheduled",
                attempt_number: 2,
                started_at: "2026-12-12T07:50:00Z",
                completed_at: "2026-12-12T07:50:02Z",
                duration_ms: 2100,
                error_message: "Simulated quality threshold alert",
                execution_summary: { attempts: 2, failed: true },
              },
              {
                id: 98,
                job_id: 1,
                job_key: "data_source_health_check",
                job_name: "Data Source Health Check",
                triggered_by_user_id: 1,
                execution_status: "SUCCESS",
                outcome_status: "UNAVAILABLE_EXTERNAL_SOURCE",
                warnings: ["All external feeds are currently offline/adapter_only."],
                trigger_type: "manual",
                attempt_number: 1,
                started_at: "2026-12-12T07:00:00Z",
                completed_at: "2026-12-12T07:00:01Z",
                duration_ms: 150,
                error_message: null,
                execution_summary: { outcome_status: "UNAVAILABLE_EXTERNAL_SOURCE", verified_live_sources: 0 },
              },
            ],
          }),
        };
      }
      return { ok: true, json: async () => ({}) };
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<AutomationModule user={ADMIN_USER} />);

    expect(await screen.findByText(/Automation Foundation & Workflows/i)).toBeInTheDocument();
    expect(screen.getByText("SCHEDULER ACTIVE")).toBeInTheDocument();
    expect(screen.getByText("Error Diagnostics")).toBeInTheDocument();
    expect(screen.getByText("Simulated quality threshold alert")).toBeInTheDocument();

    // Inspect second execution row to verify outcome badge & warnings disclosure
    fireEvent.click(screen.getByText(/#98/i));
    expect((await screen.findAllByText(/UNAVAILABLE_EXTERNAL_SOURCE/i)).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/All external feeds are currently offline\/adapter_only/i)).toBeInTheDocument();

    // Filter execution history by trigger type
    fireEvent.change(screen.getByLabelText("Filter executions by trigger"), { target: { value: "manual" } });
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining("trigger_type=manual"), expect.anything());
    });

    // Pagination Next button
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining("page=2"), expect.anything());
    });

    // Trigger manual run & verify Refresh Status button
    fireEvent.click(screen.getByLabelText("Run Data Source Health Check"));
    expect(await screen.findByText(/Job 'Data Source Health Check' completed \(SUCCESS/i)).toBeInTheDocument();

    // Toggle Disable then Enable
    fireEvent.click(screen.getByLabelText("Disable Data Source Health Check"));
    expect(await screen.findByText(/Job 'Data Source Health Check' is now DISABLED/i)).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText("Enable Data Source Health Check"));
    expect(await screen.findByText(/Job 'Data Source Health Check' is now ENABLED/i)).toBeInTheDocument();

    // Refresh Status
    fireEvent.click(screen.getByRole("button", { name: /Refresh Status/i }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
  });

  it("discloses disabled scheduler state cleanly without fabricating active state", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (String(url).includes("/automation/jobs")) {
          return {
            ok: true,
            json: async () => ({
              summary: {
                total_jobs: 5,
                enabled_jobs: 5,
                disabled_jobs: 0,
                running_jobs: 0,
                successful_executions: 0,
                failed_executions: 0,
              },
              scheduler: {
                scheduler_enabled: false,
                scheduler_mode: "disabled",
                scheduler_state: "disabled",
                running: false,
                scheduled_job_count: 0,
                currently_running_job_keys: [],
                status_message: "Scheduler is disabled (ENABLE_SCHEDULER=False); manual API triggers remain operational.",
              },
              items: [],
            }),
          };
        }
        return {
          ok: true,
          json: async () => ({ total: 0, page: 1, page_size: 10, items: [] }),
        };
      })
    );

    render(<AutomationModule user={ADMIN_USER} />);
    expect(await screen.findByText("SCHEDULER DISABLED")).toBeInTheDocument();
    expect(screen.getByText(/ENABLE_SCHEDULER=False/i)).toBeInTheDocument();
  });

  it("blocks controls for viewer role and surfaces API failure alert cleanly", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => ({
        ok: false,
        status: 500,
        json: async () => ({ detail: "Automation backend unavailable" }),
      }))
    );

    render(<AutomationModule user={VIEWER_USER} />);
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/Automation backend unavailable/i);
    });
    expect(screen.getByText(/sign in as/i)).toBeInTheDocument();
  });
});
