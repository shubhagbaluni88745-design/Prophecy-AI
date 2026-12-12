import React, { useEffect, useState } from "react";
import { Bell, Plus, Check, CheckCheck, Compass, MailX, ShieldCheck } from "lucide-react";
import { apiFetch } from "../api/client";
import { Badge } from "../components/Badge";
import { AuthUser, GeoHierarchy, NavigateScope, NavModule } from "../types/api";

interface NotificationItem {
  id: number;
  alert_id?: number | null;
  title: string;
  message: string;
  severity: string;
  category?: string;
  source_event_id?: number | null;
  related_execution_id?: number | null;
  is_read: boolean;
  acknowledged?: boolean;
  acknowledged_at?: string | null;
  delivery_channel?: string;
  email_delivery_status?: string;
  city_id?: number | null;
  locality_id?: number | null;
  target_module?: NavModule;
  is_demonstration?: boolean;
  metadata?: Record<string, unknown>;
  created_at: string;
}

interface AlertsResponse {
  alerts: Array<{
    id: number;
    name: string;
    city_id?: number | null;
    city_name: string | null;
    locality_id?: number | null;
    locality_name: string | null;
    alert_type: string;
    condition_metric: string;
    condition_operator: string;
    threshold_value: number;
    is_active: boolean;
    created_at: string;
  }>;
  notifications: NotificationItem[];
}

interface NotificationsApiResponse {
  total: number;
  unread_count: number;
  channels?: {
    in_app?: { enabled: boolean; status: string };
    email?: { enabled: boolean; configured: boolean; status: string; note?: string };
  };
  items: NotificationItem[];
}

function severityTone(severity: string): "rose" | "amber" | "slate" {
  if (severity === "critical") return "rose";
  if (severity === "warning") return "amber";
  return "slate";
}

export const AlertsModule: React.FC<{
  geo: GeoHierarchy | null;
  user: AuthUser | null;
  onNavigate?: (target: NavModule, scope?: NavigateScope) => void;
}> = ({ geo, user, onNavigate }) => {
  const [data, setData] = useState<AlertsResponse | null>(null);
  const [notifData, setNotifData] = useState<NotificationsApiResponse | null>(null);
  const [name, setName] = useState("");
  const [localityId, setLocalityId] = useState("");
  const [metric, setMetric] = useState("qoq_change_pct");
  const [operator, setOperator] = useState(">");
  const [threshold, setThreshold] = useState(5);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [severityFilter, setSeverityFilter] = useState("");

  const load = () => {
    apiFetch<AlertsResponse>("/alerts").then(setData).catch(() => {});
    if (user) {
      const qs = new URLSearchParams({ page: "1", page_size: "30" });
      if (unreadOnly) qs.set("unread_only", "true");
      if (severityFilter) qs.set("severity", severityFilter);
      apiFetch<NotificationsApiResponse>(`/notifications?${qs.toString()}`)
        .then((res) => {
          if (res && Array.isArray(res.items)) setNotifData(res);
          else setNotifData(null);
        })
        .catch(() => setNotifData(null));
    } else {
      setNotifData(null);
    }
  };

  useEffect(load, [user?.id, unreadOnly, severityFilter]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setFeedback(null);
    try {
      await apiFetch("/alerts", {
        method: "POST",
        body: JSON.stringify({
          name,
          locality_id: localityId ? Number(localityId) : null,
          alert_type: "price_movement",
          condition_metric: metric,
          condition_operator: operator,
          threshold_value: threshold,
        }),
      });
      setName("");
      setFeedback("Alert rule created.");
      load();
    } catch (err) {
      setFeedback(`Error: ${(err as Error).message}`);
    }
  };

  const markRead = async (id: number, acknowledge = false) => {
    try {
      if (user) {
        await apiFetch(`/notifications/${id}/read`, {
          method: "POST",
          body: JSON.stringify({ acknowledge }),
        });
      } else {
        await apiFetch(`/alerts/notifications/${id}/read`, { method: "PATCH" });
      }
      load();
    } catch (err) {
      setFeedback(`Sign in required to update notification: ${(err as Error).message}`);
    }
  };

  const markAllRead = async () => {
    try {
      if (user) {
        await apiFetch("/notifications/read-all", { method: "POST" });
      } else {
        await apiFetch("/alerts/notifications/read-all", { method: "PATCH" });
      }
      load();
    } catch (err) {
      setFeedback(`Sign in required to update notifications: ${(err as Error).message}`);
    }
  };

  const visibleNotifications = Array.isArray(notifData?.items)
    ? notifData.items
    : (data?.notifications || []).filter((n) => {
        if (unreadOnly && n.is_read) return false;
        if (severityFilter && n.severity !== severityFilter) return false;
        return true;
      });
  const unreadCount = typeof notifData?.unread_count === "number"
    ? notifData.unread_count
    : visibleNotifications.filter((n) => !n.is_read).length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold text-slate-50">Notification Centre &amp; Market Alerts</h1>
          <p className="text-xs text-slate-400">
            Event-aware automation notifications, critical alert acknowledgements &amp; market threshold surveillance
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge label={`UNREAD: ${unreadCount}`} tone={unreadCount > 0 ? "amber" : "emerald"} />
          {notifData?.channels?.email && (
            <span className="text-[11px] px-2 py-1 rounded bg-navy-900 border border-slate-800 text-slate-400 inline-flex items-center gap-1">
              <MailX className="w-3 h-3 text-slate-500" />
              Email: {notifData.channels.email.configured ? "Configured" : "Disabled (Not Configured)"}
            </span>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <form onSubmit={handleCreate} className="lg:col-span-4 bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3 text-xs h-fit">
          <div className="font-semibold text-sm text-slate-100 flex items-center gap-1.5">
            <Plus className="w-4 h-4 text-teal-400" /> Create Market Alert Rule
          </div>
          {!user || user.role === "viewer" ? (
            <div className="p-2.5 rounded bg-amber-950/30 border border-amber-700/40 text-amber-200">
              Sign in as Analyst or Admin (top right) to create new alert rules.
            </div>
          ) : null}
          <div>
            <label className="block text-slate-400 mb-1">Alert Name</label>
            <input type="text" required value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g., Dwarka YoY > 10%" className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100" />
          </div>
          <div>
            <label className="block text-slate-400 mb-1">Locality</label>
            <select value={localityId} onChange={(e) => setLocalityId(e.target.value)} className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100">
              <option value="">All Tracked Localities</option>
              {geo?.localities.map((l) => (
                <option key={l.id} value={l.id}>{l.name}</option>
              ))}
            </select>
          </div>
          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="block text-slate-400 mb-1">Metric</label>
              <select value={metric} onChange={(e) => setMetric(e.target.value)} className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100">
                <option value="qoq_change_pct">QoQ %</option>
                <option value="yoy_change_pct">YoY %</option>
                <option value="median_price_sqft_inr">Median ₹/sqft</option>
              </select>
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Op</label>
              <select value={operator} onChange={(e) => setOperator(e.target.value)} className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100">
                <option value=">">&gt;</option>
                <option value=">=">&gt;=</option>
                <option value="<">&lt;</option>
              </select>
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Threshold</label>
              <input type="number" step="0.5" value={threshold} onChange={(e) => setThreshold(Number(e.target.value))} className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100" />
            </div>
          </div>
          {feedback && <div className="text-teal-300">{feedback}</div>}
          <button
            type="submit"
            disabled={!user || user.role === "viewer"}
            className="w-full py-2 rounded bg-teal-600 hover:bg-teal-500 text-white font-medium disabled:opacity-40"
          >
            Save Alert Rule
          </button>
        </form>

        <div className="lg:col-span-8 space-y-4">
          <div className="bg-navy-900 border border-slate-800 rounded-lg p-4">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <h2 className="text-sm font-semibold text-slate-100 flex items-center gap-2">
                <Bell className="w-4 h-4 text-amber-400" /> Triggered Notifications ({visibleNotifications.length})
              </h2>
              <div className="flex items-center gap-2 text-xs flex-wrap">
                <select
                  aria-label="Filter notifications by severity"
                  value={severityFilter}
                  onChange={(e) => setSeverityFilter(e.target.value)}
                  className="bg-navy-950 border border-slate-700 rounded px-2 py-1 text-slate-200"
                >
                  <option value="">All Severities</option>
                  <option value="critical">Critical</option>
                  <option value="warning">Warning</option>
                  <option value="info">Info</option>
                </select>
                <button
                  type="button"
                  onClick={() => setUnreadOnly((v) => !v)}
                  className={`px-2.5 py-1 rounded border ${
                    unreadOnly
                      ? "bg-amber-500/15 border-amber-500/40 text-amber-200"
                      : "bg-navy-950 border-slate-700 text-slate-300"
                  }`}
                >
                  {unreadOnly ? "Showing Unread" : "Unread Only"}
                </button>
                {user && visibleNotifications.some((n) => !n.is_read) && (
                  <button
                    type="button"
                    onClick={markAllRead}
                    className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 inline-flex items-center gap-1"
                  >
                    <CheckCheck className="w-3.5 h-3.5" /> Mark All Read
                  </button>
                )}
              </div>
            </div>
            <div className="space-y-2">
              {visibleNotifications.length === 0 ? (
                <div className="text-xs text-slate-400">
                  {unreadOnly ? "No unread notifications." : "No notifications triggered."}
                </div>
              ) : (
                visibleNotifications.map((n) => (
                  <div key={n.id} className="p-3 rounded bg-navy-950/70 border border-slate-800 flex flex-wrap items-start justify-between gap-3 text-xs">
                    <div className="space-y-1 flex-1 min-w-[200px]">
                      <div className="font-semibold text-slate-100 flex flex-wrap items-center gap-2">
                        <span>{n.title}</span>
                        <Badge label={(n.severity || "info").toUpperCase()} tone={severityTone(n.severity || "info")} />
                        {n.category && <Badge label={n.category} tone="slate" />}
                        {!n.is_read && <Badge label="UNREAD" tone="amber" />}
                        {n.acknowledged && <Badge label="ACKNOWLEDGED" tone="emerald" />}
                        {n.is_demonstration && <Badge label="DEMO EVENT" tone="sky" />}
                      </div>
                      <p className="text-slate-300">{n.message}</p>
                      <div className="text-[11px] text-slate-500 flex flex-wrap gap-2 font-mono">
                        <span>{new Date(n.created_at).toLocaleString()}</span>
                        {n.source_event_id && <span>• Event #{n.source_event_id}</span>}
                        {n.related_execution_id && <span>• Exec #{n.related_execution_id}</span>}
                        <span>• Channel: {n.delivery_channel || "in_app"}</span>
                      </div>
                    </div>
                    <div className="flex items-center gap-1.5 shrink-0 flex-wrap">
                      {onNavigate && (
                        <>
                          {n.locality_id && (
                            <button
                              type="button"
                              onClick={() => onNavigate("explorer", { cityId: n.city_id ?? null, localityId: n.locality_id })}
                              className="px-2 py-1 rounded bg-teal-600/20 border border-teal-500/40 hover:bg-teal-600/30 text-teal-200 inline-flex items-center gap-1"
                            >
                              <Compass className="w-3 h-3" /> Locality
                            </button>
                          )}
                          {(n.locality_id || n.city_id) && (
                            <button
                              type="button"
                              onClick={() => onNavigate("forecasting", { cityId: n.city_id ?? null, localityId: n.locality_id ?? null })}
                              className="px-2 py-1 rounded bg-navy-900 border border-slate-700 hover:border-slate-500 text-slate-200"
                            >
                              Forecast
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() =>
                              onNavigate(
                                n.related_execution_id || n.source_event_id ? "automation" : (n.target_module || "surveillance"),
                                { cityId: n.city_id ?? null, localityId: n.locality_id ?? null }
                              )
                            }
                            className="px-2 py-1 rounded bg-navy-900 border border-slate-700 hover:border-slate-500 text-slate-300"
                          >
                            Investigate
                          </button>
                        </>
                      )}
                      {user && !n.acknowledged && (n.severity === "critical" || n.source_event_id) && (
                        <button
                          type="button"
                          onClick={() => void markRead(n.id, true)}
                          className="px-2 py-1 rounded bg-emerald-600/20 border border-emerald-500/40 text-emerald-200 inline-flex items-center gap-1"
                        >
                          <ShieldCheck className="w-3 h-3" /> Ack
                        </button>
                      )}
                      {!n.is_read && user && (
                        <button
                          type="button"
                          onClick={() => void markRead(n.id, false)}
                          className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 inline-flex items-center gap-1"
                        >
                          <Check className="w-3 h-3" /> Read
                        </button>
                      )}
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="bg-navy-900 border border-slate-800 rounded-lg p-4">
            <h2 className="text-sm font-semibold text-slate-100 mb-3">Active Alert Rules</h2>
            <div className="space-y-2 text-xs">
              {data?.alerts.map((a) => (
                <div key={a.id} className="p-2.5 rounded bg-navy-950/60 border border-slate-800 flex items-center justify-between">
                  <div>
                    <div className="font-medium text-slate-200">{a.name}</div>
                    <div className="text-[11px] text-slate-400">
                      {a.locality_name || "All Localities"} • {a.condition_metric} {a.condition_operator} {a.threshold_value}
                    </div>
                  </div>
                  <Badge label={a.is_active ? "ACTIVE" : "PAUSED"} tone={a.is_active ? "teal" : "slate"} />
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
