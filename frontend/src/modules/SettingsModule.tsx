import React, { useEffect, useMemo, useState } from "react";
import { Bell, Bookmark, CheckCircle2, KeyRound, MailX, Plus, Shield, Sliders, Star, Trash2 } from "lucide-react";
import { apiFetch } from "../api/client";
import { Badge } from "../components/Badge";
import type {
  AuthUser,
  GeoHierarchy,
  NavigateScope,
  NavModule,
  SavedSearchItem,
  UserPreferences,
  WatchlistItem,
} from "../types/api";

export const SettingsModule: React.FC<{
  user: AuthUser | null;
  geo?: GeoHierarchy | null;
  preferences?: UserPreferences | null;
  onPreferencesUpdated?: (prefs: UserPreferences) => void;
  onNavigate?: (target: NavModule, scope?: NavigateScope) => void;
}> = ({ user, geo = null, preferences = null, onPreferencesUpdated, onNavigate }) => {
  const [health, setHealth] = useState<{ status: string; database_connected: boolean; demonstration_mode: boolean; version: string } | null>(null);

  const [cityId, setCityId] = useState<string>(preferences?.default_city_id ? String(preferences.default_city_id) : "");
  const [localityId, setLocalityId] = useState<string>(preferences?.default_locality_id ? String(preferences.default_locality_id) : "");
  const [category, setCategory] = useState<UserPreferences["preferred_property_category"]>(
    preferences?.preferred_property_category || "apartment"
  );
  const [segment, setSegment] = useState<UserPreferences["preferred_property_segment"]>(
    preferences?.preferred_property_segment || "residential"
  );
  const [theme, setTheme] = useState<"navy" | "slate">(preferences?.preferred_theme || "navy");
  const [compactDensity, setCompactDensity] = useState<boolean>(Boolean(preferences?.compact_density));
  const [notifyPrice, setNotifyPrice] = useState<boolean>(preferences?.notify_price_alerts ?? true);
  const [notifyDrift, setNotifyDrift] = useState<boolean>(preferences?.notify_drift_alerts ?? true);
  const [widgets, setWidgets] = useState<Record<string, boolean>>(
    preferences?.dashboard_widgets || {
      watchlist: true,
      alerts: true,
      reports: true,
      scenarios: true,
      model_health: true,
    }
  );
  const [prefFeedback, setPrefFeedback] = useState<string | null>(null);

  const [watchlist, setWatchlist] = useState<WatchlistItem[]>([]);
  const [searches, setSearches] = useState<SavedSearchItem[]>([]);
  const [newSearchName, setNewSearchName] = useState("");
  const [newSearchModule, setNewSearchModule] = useState<NavModule>("explorer");
  const [editSearchId, setEditSearchId] = useState<number | null>(null);
  const [editSearchName, setEditSearchName] = useState("");

  // Phase A2 Notification Channel & Severity Preferences
  const [inAppEnabled, setInAppEnabled] = useState<boolean>(true);
  const [emailEnabled, setEmailEnabled] = useState<boolean>(false);
  const [emailConfigured, setEmailConfigured] = useState<boolean>(false);
  const [minSeverity, setMinSeverity] = useState<"info" | "warning" | "critical">("info");
  const [notifySystemFailures, setNotifySystemFailures] = useState<boolean>(true);
  const [notifyDataQuality, setNotifyDataQuality] = useState<boolean>(true);
  const [notifyAutomationEvents, setNotifyAutomationEvents] = useState<boolean>(true);
  const [notifPrefMsg, setNotifPrefMsg] = useState<string | null>(null);

  useEffect(() => {
    fetch("/health")
      .then((r) => r.json())
      .then(setHealth)
      .catch(() => {});
  }, []);

  const loadWorkspaceLists = () => {
    if (!user) {
      setWatchlist([]);
      setSearches([]);
      return;
    }
    apiFetch<{ items: WatchlistItem[] }>("/workspace/watchlist")
      .then((res) => setWatchlist(res.items || []))
      .catch(() => {});
    apiFetch<{ items: SavedSearchItem[] }>("/workspace/searches")
      .then((res) => setSearches(res.items || []))
      .catch(() => {});
  };

  useEffect(() => {
    if (!user) return;
    apiFetch<UserPreferences>("/workspace/preferences")
      .then((p) => {
        setCityId(p.default_city_id ? String(p.default_city_id) : "");
        setLocalityId(p.default_locality_id ? String(p.default_locality_id) : "");
        setCategory(p.preferred_property_category);
        setSegment(p.preferred_property_segment);
        setTheme(p.preferred_theme);
        setCompactDensity(p.compact_density);
        setNotifyPrice(p.notify_price_alerts);
        setNotifyDrift(p.notify_drift_alerts);
        if (p.dashboard_widgets) setWidgets(p.dashboard_widgets);
      })
      .catch(() => {});
    apiFetch<{
      in_app_notifications_enabled: boolean;
      email_notifications_enabled: boolean;
      email_delivery_available: boolean;
      minimum_notification_severity: "info" | "warning" | "critical";
      notify_system_failures: boolean;
      notify_data_quality: boolean;
      notify_automation_events: boolean;
    }>("/notifications/preferences")
      .then((np) => {
        setInAppEnabled(np.in_app_notifications_enabled);
        setEmailEnabled(np.email_notifications_enabled);
        setEmailConfigured(np.email_delivery_available);
        setMinSeverity(np.minimum_notification_severity || "info");
        setNotifySystemFailures(np.notify_system_failures);
        setNotifyDataQuality(np.notify_data_quality);
        setNotifyAutomationEvents(np.notify_automation_events);
      })
      .catch(() => {});
    loadWorkspaceLists();
  }, [user?.id]);

  const handleSaveNotificationPrefs = async (e: React.FormEvent) => {
    e.preventDefault();
    setNotifPrefMsg(null);
    try {
      const saved = await apiFetch<{
        email_notifications_enabled: boolean;
        email_delivery_available: boolean;
        warning?: string;
      }>("/notifications/preferences", {
        method: "PUT",
        body: JSON.stringify({
          in_app_notifications_enabled: inAppEnabled,
          email_notifications_enabled: emailEnabled,
          minimum_notification_severity: minSeverity,
          notify_price_alerts: notifyPrice,
          notify_drift_alerts: notifyDrift,
          notify_system_failures: notifySystemFailures,
          notify_data_quality: notifyDataQuality,
          notify_automation_events: notifyAutomationEvents,
        }),
      });
      setEmailEnabled(saved.email_notifications_enabled);
      setEmailConfigured(saved.email_delivery_available);
      setNotifPrefMsg(saved.warning || "Notification preferences saved.");
    } catch (err) {
      setNotifPrefMsg(`Failed to save notification preferences: ${(err as Error).message}`);
    }
  };

  const cityLocalities = useMemo(() => {
    if (!geo?.localities || !cityId) return [];
    return geo.localities.filter((l) => String(l.city_id) === cityId);
  }, [geo, cityId]);

  const handleSavePrefs = async (e: React.FormEvent) => {
    e.preventDefault();
    setPrefFeedback(null);
    try {
      const saved = await apiFetch<UserPreferences>("/workspace/preferences", {
        method: "PUT",
        body: JSON.stringify({
          default_city_id: cityId ? Number(cityId) : null,
          default_locality_id: localityId ? Number(localityId) : null,
          preferred_property_category: category,
          preferred_property_segment: segment,
          preferred_theme: theme,
          compact_density: compactDensity,
          notify_price_alerts: notifyPrice,
          notify_drift_alerts: notifyDrift,
          dashboard_widgets: widgets,
        }),
      });
      onPreferencesUpdated?.(saved);
      setPrefFeedback("Preferences saved securely for your account.");
    } catch (err) {
      setPrefFeedback(`Failed to save preferences: ${(err as Error).message}`);
    }
  };

  const handleCreateSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newSearchName.trim()) return;
    try {
      await apiFetch("/workspace/searches", {
        method: "POST",
        body: JSON.stringify({
          name: newSearchName.trim(),
          target_module: newSearchModule,
          city_id: cityId ? Number(cityId) : null,
          locality_id: localityId ? Number(localityId) : null,
          property_category: category,
          property_segment: segment,
          filters: {},
        }),
      });
      setNewSearchName("");
      loadWorkspaceLists();
    } catch (err) {
      setPrefFeedback(`Could not save search: ${(err as Error).message}`);
    }
  };

  const handleRenameSearch = async (id: number) => {
    if (!editSearchName.trim()) return;
    try {
      await apiFetch(`/workspace/searches/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ name: editSearchName.trim() }),
      });
      setEditSearchId(null);
      setEditSearchName("");
      loadWorkspaceLists();
    } catch {
      // ignore
    }
  };

  const handleDeleteSearch = async (id: number) => {
    await apiFetch(`/workspace/searches/${id}`, { method: "DELETE" }).catch(() => {});
    loadWorkspaceLists();
  };

  const handleRemoveWatch = async (id: number) => {
    await apiFetch(`/workspace/watchlist/${id}`, { method: "DELETE" }).catch(() => {});
    loadWorkspaceLists();
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-50">Platform Settings, Personalization &amp; Security</h1>
        <p className="text-xs text-slate-400">
          Workspace defaults, saved searches, watchlist management, DPDP data-minimization &amp; external credential requirements
        </p>
      </div>

      {/* Personalization Form */}
      <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-4 text-xs">
        <div className="flex items-center justify-between border-b border-slate-800 pb-2">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
            <Sliders className="w-4 h-4 text-teal-400" /> Workspace Personalization &amp; Display Preferences
          </div>
          <Badge label={user ? "ACCOUNT SYNCED" : "SIGN IN REQUIRED"} tone={user ? "teal" : "amber"} />
        </div>

        {!user ? (
          <div role="status" className="p-3 rounded bg-amber-950/30 border border-amber-700/40 text-amber-200">
            Sign in (top right) to persist default city/locality, display density, notification preferences, watchlists, and saved searches under your account.
          </div>
        ) : (
          <form onSubmit={handleSavePrefs} className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <div>
                <label htmlFor="pref-city" className="block text-slate-400 mb-1">Default City</label>
                <select
                  id="pref-city"
                  value={cityId}
                  onChange={(e) => {
                    setCityId(e.target.value);
                    setLocalityId("");
                  }}
                  className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100"
                >
                  <option value="">Pilot Default (Delhi NCR)</option>
                  {geo?.cities.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name} ({c.state_name})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="pref-locality" className="block text-slate-400 mb-1">Default Locality</label>
                <select
                  id="pref-locality"
                  value={localityId}
                  onChange={(e) => setLocalityId(e.target.value)}
                  disabled={!cityId}
                  className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100 disabled:opacity-50"
                >
                  <option value="">All City Localities</option>
                  {cityLocalities.map((l) => (
                    <option key={l.id} value={l.id}>{l.name}</option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="pref-category" className="block text-slate-400 mb-1">Preferred Property Category</label>
                <select
                  id="pref-category"
                  value={category}
                  onChange={(e) => setCategory(e.target.value as UserPreferences["preferred_property_category"])}
                  className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100"
                >
                  <option value="apartment">Apartment</option>
                  <option value="builder_floor">Builder Floor</option>
                  <option value="independent_house">Independent House</option>
                  <option value="villa">Villa</option>
                  <option value="plot">Plot</option>
                </select>
              </div>
              <div>
                <label htmlFor="pref-segment" className="block text-slate-400 mb-1">Preferred Segment</label>
                <select
                  id="pref-segment"
                  value={segment}
                  onChange={(e) => setSegment(e.target.value as UserPreferences["preferred_property_segment"])}
                  className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100"
                >
                  <option value="residential">Residential</option>
                  <option value="commercial">Commercial</option>
                </select>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 items-center pt-1">
              <div>
                <label htmlFor="pref-theme" className="block text-slate-400 mb-1">Surface Contrast Theme</label>
                <select
                  id="pref-theme"
                  value={theme}
                  onChange={(e) => setTheme(e.target.value as "navy" | "slate")}
                  className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100"
                >
                  <option value="navy">Deep Navy (Default)</option>
                  <option value="slate">High-Contrast Slate</option>
                </select>
              </div>
              <label className="flex items-center gap-2 text-slate-300 cursor-pointer pt-4">
                <input
                  type="checkbox"
                  checked={compactDensity}
                  onChange={(e) => setCompactDensity(e.target.checked)}
                  className="accent-teal-500"
                />
                Compact Layout Density
              </label>
              <label className="flex items-center gap-2 text-slate-300 cursor-pointer pt-4">
                <input
                  type="checkbox"
                  checked={notifyPrice}
                  onChange={(e) => setNotifyPrice(e.target.checked)}
                  className="accent-teal-500"
                />
                Price &amp; Anomaly Notifications
              </label>
              <label className="flex items-center gap-2 text-slate-300 cursor-pointer pt-4">
                <input
                  type="checkbox"
                  checked={notifyDrift}
                  onChange={(e) => setNotifyDrift(e.target.checked)}
                  className="accent-teal-500"
                />
                Model Drift Alert Notifications
              </label>
            </div>

            <div className="flex flex-wrap items-center gap-3 pt-1 border-t border-slate-800/80">
              <span className="text-slate-400">Overview Dashboard Cards:</span>
              {Object.entries(widgets).map(([key, enabled]) => (
                <label key={key} className="flex items-center gap-1.5 text-slate-300 cursor-pointer capitalize">
                  <input
                    type="checkbox"
                    checked={enabled}
                    onChange={(e) => setWidgets((prev) => ({ ...prev, [key]: e.target.checked }))}
                    className="accent-teal-500"
                  />
                  {key.replace("_", " ")}
                </label>
              ))}
            </div>

            {prefFeedback && (
              <div role="status" className="text-teal-300 flex items-center gap-1.5">
                <CheckCircle2 className="w-3.5 h-3.5" /> {prefFeedback}
              </div>
            )}

            <button
              type="submit"
              className="px-4 py-2 rounded bg-teal-600 hover:bg-teal-500 text-white font-medium"
            >
              Save Workspace Preferences
            </button>
          </form>
        )}
      </div>

      {/* Saved Searches & Watchlist */}
      {user && (
        <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-2">
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <Bell className="w-4 h-4 text-amber-400" /> Event Notification Channels &amp; Preferences
            </div>
            <Badge
              label={emailConfigured ? "EMAIL CONFIGURED" : "EMAIL NOT CONFIGURED"}
              tone={emailConfigured ? "emerald" : "slate"}
            />
          </div>
          {!emailConfigured && (
            <div className="p-2.5 rounded bg-slate-900/70 border border-slate-700 text-slate-300 flex items-center gap-2">
              <MailX className="w-4 h-4 text-slate-400 shrink-0" />
              <span>
                Email delivery is currently <strong>disabled / not configured</strong> on the server. Notifications
                are persisted in-app in the Notification Centre and are never reported as emailed.
              </span>
            </div>
          )}
          <form onSubmit={handleSaveNotificationPrefs} className="space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <div>
                <label htmlFor="notif-min-sev" className="block text-slate-400 mb-1">Minimum Severity</label>
                <select
                  id="notif-min-sev"
                  value={minSeverity}
                  onChange={(e) => setMinSeverity(e.target.value as "info" | "warning" | "critical")}
                  className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100"
                >
                  <option value="info">Info &amp; Above</option>
                  <option value="warning">Warning &amp; Critical</option>
                  <option value="critical">Critical Only</option>
                </select>
              </div>
              <label className="flex items-center gap-2 text-slate-300 cursor-pointer pt-4">
                <input type="checkbox" checked={inAppEnabled} onChange={(e) => setInAppEnabled(e.target.checked)} className="accent-teal-500" />
                In-App Notifications
              </label>
              <label className="flex items-center gap-2 text-slate-300 cursor-pointer pt-4">
                <input
                  type="checkbox"
                  checked={emailEnabled}
                  disabled={!emailConfigured}
                  onChange={(e) => setEmailEnabled(e.target.checked)}
                  className="accent-teal-500 disabled:opacity-40"
                />
                Email Delivery {emailConfigured ? "(SMTP)" : "(Disabled)"}
              </label>
              <label className="flex items-center gap-2 text-slate-300 cursor-pointer pt-4">
                <input type="checkbox" checked={notifySystemFailures} onChange={(e) => setNotifySystemFailures(e.target.checked)} className="accent-teal-500" />
                Critical System Failures
              </label>
            </div>
            <div className="flex flex-wrap gap-4">
              <label className="flex items-center gap-2 text-slate-300 cursor-pointer">
                <input type="checkbox" checked={notifyDataQuality} onChange={(e) => setNotifyDataQuality(e.target.checked)} className="accent-teal-500" />
                Data Quality &amp; Source Outages
              </label>
              <label className="flex items-center gap-2 text-slate-300 cursor-pointer">
                <input type="checkbox" checked={notifyAutomationEvents} onChange={(e) => setNotifyAutomationEvents(e.target.checked)} className="accent-teal-500" />
                Automation Failure &amp; Recovery Events
              </label>
            </div>
            {notifPrefMsg && <div role="status" className="text-teal-300">{notifPrefMsg}</div>}
            <button type="submit" className="px-4 py-1.5 rounded bg-navy-800 border border-slate-700 hover:border-teal-500/50 text-slate-100 font-medium">
              Save Notification Preferences
            </button>
          </form>
        </div>
      )}

      {user && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
          <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3">
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <Bookmark className="w-4 h-4 text-teal-400" /> Saved Searches ({searches.length})
            </div>
            <form onSubmit={handleCreateSearch} className="flex gap-2">
              <input
                type="text"
                value={newSearchName}
                onChange={(e) => setNewSearchName(e.target.value)}
                placeholder="Name saved search (uses default city/locality)"
                className="flex-1 bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100"
                required
              />
              <select
                aria-label="Target module"
                value={newSearchModule}
                onChange={(e) => setNewSearchModule(e.target.value as NavModule)}
                className="bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
              >
                <option value="explorer">Explorer</option>
                <option value="forecasting">Forecasts</option>
                <option value="market">Market</option>
                <option value="valuation">Valuation</option>
                <option value="simulation">Simulation</option>
              </select>
              <button type="submit" className="px-2.5 py-1.5 rounded bg-teal-600 hover:bg-teal-500 text-white inline-flex items-center gap-1">
                <Plus className="w-3.5 h-3.5" /> Save
              </button>
            </form>
            {searches.length === 0 ? (
              <div className="text-slate-500">No saved searches created yet.</div>
            ) : (
              <div className="space-y-1.5 max-h-52 overflow-y-auto">
                {searches.map((s) => (
                  <div key={s.id} className="p-2 rounded bg-navy-950 border border-slate-800 space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <button
                        type="button"
                        onClick={() =>
                          onNavigate?.(s.target_module, {
                            cityId: s.city_id,
                            localityId: s.locality_id,
                            propertyCategory: s.property_category,
                            propertySegment: s.property_segment,
                          })
                        }
                        className="font-medium text-teal-300 hover:underline text-left truncate"
                      >
                        {s.name}
                      </button>
                      <div className="flex items-center gap-2 shrink-0">
                        <button
                          type="button"
                          onClick={() => {
                            setEditSearchId(s.id);
                            setEditSearchName(s.name);
                          }}
                          className="text-slate-400 hover:text-slate-200"
                        >
                          Rename
                        </button>
                        <button
                          type="button"
                          aria-label={`Delete saved search ${s.name}`}
                          onClick={() => handleDeleteSearch(s.id)}
                          className="text-slate-400 hover:text-rose-400"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                    <div className="text-[11px] text-slate-400">
                      {s.city_name || "All cities"} {s.locality_name ? `• ${s.locality_name}` : ""} • {s.target_module}
                    </div>
                    {editSearchId === s.id && (
                      <div className="flex gap-1.5 pt-1">
                        <input
                          type="text"
                          value={editSearchName}
                          onChange={(e) => setEditSearchName(e.target.value)}
                          className="flex-1 bg-navy-900 border border-slate-700 rounded px-2 py-1 text-slate-100"
                        />
                        <button type="button" onClick={() => handleRenameSearch(s.id)} className="px-2 py-1 rounded bg-teal-600 text-white">
                          Save
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3">
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <Star className="w-4 h-4 text-amber-400" /> Watchlist Localities ({watchlist.length})
            </div>
            {watchlist.length === 0 ? (
              <div className="text-slate-500">No saved localities yet. Open Locality Explorer to star localities.</div>
            ) : (
              <div className="space-y-1.5 max-h-60 overflow-y-auto">
                {watchlist.map((w) => (
                  <div key={w.id} className="p-2 rounded bg-navy-950 border border-slate-800 flex items-center justify-between gap-2">
                    <button
                      type="button"
                      onClick={() => onNavigate?.("explorer", { cityId: w.city_id, localityId: w.locality_id })}
                      className="text-left hover:text-teal-300"
                    >
                      <div className="font-medium text-slate-200">{w.locality_name}, {w.city_name}</div>
                      <div className="text-[11px] text-slate-400">{w.data_availability_status.replace(/_/g, " ")}</div>
                    </button>
                    <button
                      type="button"
                      aria-label={`Remove ${w.locality_name}`}
                      onClick={() => handleRemoveWatch(w.id)}
                      className="text-slate-400 hover:text-rose-400"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Existing Runtime & External Key Documentation */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
        <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-2.5">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
            <Shield className="w-4 h-4 text-teal-400" /> Runtime &amp; Security Posture
          </div>
          <div className="flex justify-between">
            <span className="text-slate-400">Backend API Status</span>
            <Badge label={(health?.status || "checking").toUpperCase()} tone={health?.database_connected ? "emerald" : "amber"} />
          </div>
          <div className="flex justify-between">
            <span className="text-slate-400">Demonstration Mode</span>
            <Badge label={health?.demonstration_mode ? "ENABLED (LABELED)" : "DISABLED"} tone="amber" />
          </div>
          <div className="flex justify-between">
            <span className="text-slate-400">Authenticated User</span>
            <span className="font-mono text-slate-200">{user ? `${user.email} (${user.role})` : "Anonymous Read-Only"}</span>
          </div>
          <div className="text-slate-400 pt-2 border-t border-slate-800">
            Personal data minimization (DPDP framework): Only analytical workspace defaults and account identifiers are stored;
            PII is redacted from structured logs, and all market analytics operate on aggregated or synthetic records.
          </div>
        </div>

        <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-2.5">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
            <KeyRound className="w-4 h-4 text-sky-400" /> External Integration Keys (.env)
          </div>
          <ul className="space-y-1.5 text-slate-300">
            <li>• <code className="text-teal-300">DATA_GOV_IN_API_KEY</code> — Open Government Data India API access.</li>
            <li>• <code className="text-teal-300">LICENSED_LISTINGS_API_URL</code> &amp; <code className="text-teal-300">LICENSED_LISTINGS_API_KEY</code> — Contracted portal listing feeds.</li>
            <li>• <code className="text-teal-300">LLM_PROVIDER</code> &amp; <code className="text-teal-300">LLM_API_KEY</code> — Optional Gemini / OpenAI synthesis on top of deterministic backend tools.</li>
            <li>• <code className="text-teal-300">DATABASE_URL</code> — PostgreSQL + PostGIS connection string for production/Docker.</li>
          </ul>
        </div>
      </div>
    </div>
  );
};
