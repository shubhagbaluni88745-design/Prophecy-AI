import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { AlertsModule } from "./AlertsModule";
import { SettingsModule } from "./SettingsModule";
import { AutomationModule } from "./AutomationModule";
import type { AuthUser } from "../types/api";

const ADMIN_USER: AuthUser = {
  id: 1,
  email: "admin@prophecy.ai",
  full_name: "Admin User",
  role: "admin",
};

describe("Phase A2 Notification Centre, Preferences & Event Orchestration UI", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders Notification Centre with severity badges, email-disabled disclosure, read and ack", async () => {
    let isRead = false;
    let acknowledged = false;
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      const u = String(url);
      if (u.includes("/alerts")) {
        return { ok: true, json: async () => ({ alerts: [], notifications: [] }) };
      }
      if (u.includes("/notifications/10/read") && init?.method === "POST") {
        isRead = true;
        acknowledged = true;
        return { ok: true, json: async () => ({ notification: { id: 10, is_read: true, acknowledged: true } }) };
      }
      if (u.includes("/notifications")) {
        return {
          ok: true,
          json: async () => ({
            total: 1,
            unread_count: isRead ? 0 : 1,
            channels: {
              in_app: { enabled: true, status: "active" },
              email: { enabled: false, configured: false, status: "disabled_not_configured" },
            },
            items: [
              {
                id: 10,
                title: "System Health Degraded",
                message: "Database check failed cleanly.",
                severity: "critical",
                category: "critical_system_failure",
                source_event_id: 5,
                related_execution_id: 12,
                is_read: isRead,
                acknowledged,
                delivery_channel: "in_app",
                email_delivery_status: "disabled_not_configured",
                created_at: "2026-12-12T08:40:00Z",
              },
            ],
          }),
        };
      }
      return { ok: true, json: async () => ({}) };
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<AlertsModule geo={null} user={ADMIN_USER} />);
    expect(await screen.findByText(/System Health Degraded/i)).toBeInTheDocument();
    expect(screen.getByText(/Email: Disabled \(Not Configured\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Event #5/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Ack/i }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/notifications/10/read"),
        expect.objectContaining({ method: "POST" })
      );
    });
  });

  it("renders Notification Preferences in Settings with email disabled state", async () => {
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      const u = String(url);
      if (u.includes("/notifications/preferences") && init?.method === "PUT") {
        return {
          ok: true,
          json: async () => ({
            in_app_notifications_enabled: true,
            email_notifications_enabled: false,
            email_delivery_available: false,
            minimum_notification_severity: "warning",
          }),
        };
      }
      if (u.includes("/notifications/preferences")) {
        return {
          ok: true,
          json: async () => ({
            in_app_notifications_enabled: true,
            email_notifications_enabled: false,
            email_delivery_available: false,
            minimum_notification_severity: "info",
            notify_system_failures: true,
            notify_data_quality: true,
            notify_automation_events: true,
          }),
        };
      }
      return { ok: true, json: async () => ({ items: [] }) };
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<SettingsModule user={ADMIN_USER} />);
    expect(await screen.findByText(/Event Notification Channels & Preferences/i)).toBeInTheDocument();
    expect(screen.getByText("EMAIL NOT CONFIGURED")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Save Notification Preferences/i }));
    expect(await screen.findByText(/Notification preferences saved/i)).toBeInTheDocument();
  });

  it("switches to Event Outbox and Orchestration Pipelines tabs cleanly inside AutomationModule", async () => {
    const fetchMock = vi.fn(async (url: string) => {
      const u = String(url);
      if (u.includes("/automation/jobs")) {
        return {
          ok: true,
          json: async () => ({
            summary: { total_jobs: 5, enabled_jobs: 5, disabled_jobs: 0, running_jobs: 0, successful_executions: 1, failed_executions: 0 },
            scheduler: { scheduler_enabled: true, running: true, scheduled_job_count: 5, currently_running_job_keys: [] },
            items: [],
          }),
        };
      }
      if (u.includes("/automation/events/9/retry")) {
        return {
          ok: true,
          json: async () => ({
            event: {
              id: 9,
              event_uid: "evt_9",
              event_type: "AUTOMATION_JOB_FAILED",
              event_source: "automation:test",
              correlation_id: "corr_9",
              idempotency_key: "idem_9",
              payload: {},
              processing_status: "PROCESSED",
              retry_count: 1,
              max_retries: 3,
              processed_at: "2026-12-12T08:45:00Z",
              processing_duration_ms: 4.2,
              error_details: null,
              result_summary: { event_processed: true, notifications_delivered_externally: 0 },
              source_execution_id: 1,
              created_at: "2026-12-12T08:40:00Z",
            },
          }),
        };
      }
      if (u.includes("/automation/events")) {
        return {
          ok: true,
          json: async () => ({
            total: 1,
            metrics: {
              pending_event_count: 0,
              processing_event_count: 0,
              processed_event_count: 0,
              failed_event_count: 1,
              retried_event_count: 1,
              average_processing_ms: 8.5,
              oldest_pending_age_seconds: null,
            },
            items: [
              {
                id: 9,
                event_uid: "evt_9",
                event_type: "AUTOMATION_JOB_FAILED",
                event_source: "automation:test",
                correlation_id: "corr_9",
                idempotency_key: "idem_9",
                payload: {},
                processing_status: "FAILED",
                retry_count: 3,
                max_retries: 3,
                processed_at: null,
                processing_duration_ms: 8.5,
                error_details: "Temporary failure",
                result_summary: {},
                source_execution_id: 1,
                created_at: "2026-12-12T08:40:00Z",
              },
            ],
          }),
        };
      }
      if (u.includes("/automation/rules")) {
        return {
          ok: true,
          json: async () => ({
            items: [
              {
                id: 1,
                rule_key: "rule_automation_job_failed",
                name: "Automation Job Execution Failed",
                event_type: "AUTOMATION_JOB_FAILED",
                severity: "warning",
                is_enabled: true,
                cooldown_minutes: 30,
                dedup_window_minutes: 60,
                action_type: "notify",
                target_workflow_key: null,
                notification_category: "automation_failure",
                threshold_note: "Triggered on terminal FAILED status.",
                last_triggered_at: null,
              },
            ],
          }),
        };
      }
      if (u.includes("/automation/workflows/executions")) {
        return {
          ok: true,
          json: async () => ({
            total: 1,
            items: [
              {
                id: 3,
                workflow_id: 1,
                workflow_key: "data_intelligence_pipeline",
                workflow_name: "Data Intelligence Pipeline",
                trigger_type: "manual",
                correlation_id: "wf_corr_3",
                trigger_event_id: null,
                status: "PARTIAL_SUCCESS",
                steps: [
                  { step_index: 1, step_key: "source_health", job_key: "data_source_health_check", status: "SUCCESS", execution_id: 20, duration_ms: 15 },
                  { step_index: 2, step_key: "model_reliability", job_key: "model_reliability_monitoring", status: "SKIPPED", execution_id: null, duration_ms: 0, skip_reason: "Skipped: INSUFFICIENT_DATA" },
                ],
                summary: {},
                started_at: "2026-12-12T08:40:00Z",
                completed_at: "2026-12-12T08:40:01Z",
                duration_ms: 15,
                error_message: null,
              },
            ],
          }),
        };
      }
      if (u.includes("/automation/workflows")) {
        return {
          ok: true,
          json: async () => ({
            items: [
              {
                id: 1,
                workflow_key: "data_intelligence_pipeline",
                name: "Data Intelligence Pipeline",
                description: "Sequentially checks source, quality, reliability, and surveillance.",
                is_enabled: true,
                steps: [
                  { step_key: "source_health", job_key: "data_source_health_check", depends_on: [], condition: "always", required: true },
                ],
                last_run_id: 3,
                last_run_status: "PARTIAL_SUCCESS",
                last_run_at: "2026-12-12T08:40:01Z",
              },
            ],
          }),
        };
      }
      return { ok: true, json: async () => ({ total: 0, page: 1, page_size: 10, items: [] }) };
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<AutomationModule user={ADMIN_USER} />);
    expect(await screen.findByText(/Automation Foundation & Workflows/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Event Outbox & Rules/i }));
    expect(await screen.findByText(/Transactional Event Queue/i)).toBeInTheDocument();
    expect(screen.getByText(/Automation Job Execution Failed/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Retry Event #9/i }));
    expect(await screen.findByText(/Event #9 .* PROCESSED/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Orchestration Pipelines/i }));
    expect((await screen.findAllByText(/Data Intelligence Pipeline/i)).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/Skipped: INSUFFICIENT_DATA/i)).toBeInTheDocument();
  });
});
