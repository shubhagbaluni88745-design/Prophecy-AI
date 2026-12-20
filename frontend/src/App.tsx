import React, { Suspense, lazy, useCallback, useEffect, useState } from "react";
import {
  Activity,
  ArrowLeftRight,
  BarChart3,
  Bell,
  Bot,
  Calculator,
  Database,
  FlaskConical,
  Globe2,
  Landmark,
  LayoutDashboard,
  LineChart,
  LogIn,
  LogOut,
  Menu,
  Newspaper,
  Settings,
  ShieldAlert,
  TrendingUp,
  X,
} from "lucide-react";
import { apiFetch, setStoredAuth } from "./api/client";
import { Badge } from "./components/Badge";
import { ErrorBoundary } from "./components/ErrorBoundary";
import type { AuthUser, GeoHierarchy, NavigateScope, NavModule, UserPreferences } from "./types/api";

// Route/module-level code splitting to keep initial bundle compact and responsive
const OverviewModule = lazy(() => import("./modules/OverviewModule").then((m) => ({ default: m.OverviewModule })));
const MarketIntelligenceModule = lazy(() => import("./modules/MarketIntelligenceModule").then((m) => ({ default: m.MarketIntelligenceModule })));
const PriceForecastingModule = lazy(() => import("./modules/PriceForecastingModule").then((m) => ({ default: m.PriceForecastingModule })));
const PropertyValuationModule = lazy(() => import("./modules/PropertyValuationModule").then((m) => ({ default: m.PropertyValuationModule })));
const InvestmentYieldModule = lazy(() => import("./modules/InvestmentYieldModule").then((m) => ({ default: m.InvestmentYieldModule })));
const MarketSimulationModule = lazy(() => import("./modules/MarketSimulationModule").then((m) => ({ default: m.MarketSimulationModule })));
const LocalityExplorerModule = lazy(() => import("./modules/LocalityExplorerModule").then((m) => ({ default: m.LocalityExplorerModule })));
const LocalityComparisonModule = lazy(() => import("./modules/LocalityComparisonModule").then((m) => ({ default: m.LocalityComparisonModule })));
const MarketSurveillanceModule = lazy(() => import("./modules/MarketSurveillanceModule").then((m) => ({ default: m.MarketSurveillanceModule })));
const NewsInfraModule = lazy(() => import("./modules/NewsInfraModule").then((m) => ({ default: m.NewsInfraModule })));
const AIAssistantModule = lazy(() => import("./modules/AIAssistantModule").then((m) => ({ default: m.AIAssistantModule })));
const AlertsModule = lazy(() => import("./modules/AlertsModule").then((m) => ({ default: m.AlertsModule })));
const DataReliabilityModule = lazy(() => import("./modules/DataReliabilityModule").then((m) => ({ default: m.DataReliabilityModule })));
const ModelPerformanceModule = lazy(() => import("./modules/ModelPerformanceModule").then((m) => ({ default: m.ModelPerformanceModule })));
const AutomationModule = lazy(() => import("./modules/AutomationModule").then((m) => ({ default: m.AutomationModule })));
const SettingsModule = lazy(() => import("./modules/SettingsModule").then((m) => ({ default: m.SettingsModule })));

const NAV_ITEMS: Array<{ id: NavModule; label: string; icon: React.ReactNode }> = [
  { id: "overview", label: "Overview", icon: <LayoutDashboard className="w-4 h-4" /> },
  { id: "market", label: "Market Intelligence", icon: <BarChart3 className="w-4 h-4" /> },
  { id: "forecasting", label: "Price Forecasting", icon: <TrendingUp className="w-4 h-4" /> },
  { id: "valuation", label: "Property Valuation", icon: <Calculator className="w-4 h-4" /> },
  { id: "investment", label: "Investment & Rental Yield", icon: <Landmark className="w-4 h-4" /> },
  { id: "simulation", label: "Market Simulation", icon: <FlaskConical className="w-4 h-4" /> },
  { id: "explorer", label: "Locality Explorer", icon: <Globe2 className="w-4 h-4" /> },
  { id: "compare", label: "Locality Comparison", icon: <ArrowLeftRight className="w-4 h-4" /> },
  { id: "surveillance", label: "Market Surveillance", icon: <ShieldAlert className="w-4 h-4" /> },
  { id: "news", label: "News & Infrastructure", icon: <Newspaper className="w-4 h-4" /> },
  { id: "assistant", label: "AI Research Assistant", icon: <Bot className="w-4 h-4" /> },
  { id: "alerts", label: "Alerts & Notifications", icon: <Bell className="w-4 h-4" /> },
  { id: "data_reliability", label: "Data Reliability", icon: <Database className="w-4 h-4" /> },
  { id: "model_performance", label: "Model Performance", icon: <LineChart className="w-4 h-4" /> },
  { id: "automation", label: "Automation", icon: <Activity className="w-4 h-4" /> },
  { id: "settings", label: "Settings", icon: <Settings className="w-4 h-4" /> },
];

const VALID_MODULES = new Set<NavModule>(NAV_ITEMS.map((n) => n.id));

function parsePositiveIntParam(raw: string | null): number | null {
  if (!raw) return null;
  const parsed = Number(raw);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
}

function readUrlGeoState(): { active: NavModule; scope: NavigateScope } {
  if (typeof window === "undefined") return { active: "overview", scope: {} };
  const params = new URLSearchParams(window.location.search);
  const rawMod = params.get("module") as NavModule | null;
  const active: NavModule = rawMod && VALID_MODULES.has(rawMod) ? rawMod : "overview";
  const scope: NavigateScope = {};
  const stateId = parsePositiveIntParam(params.get("state_id"));
  const cityId = parsePositiveIntParam(params.get("city_id"));
  const localityId = parsePositiveIntParam(params.get("locality_id"));
  const scenarioId = parsePositiveIntParam(params.get("scenario_id"));
  const reportRecordId = parsePositiveIntParam(params.get("report_id"));
  if (stateId !== null) scope.stateId = stateId;
  if (cityId !== null) scope.cityId = cityId;
  else if (stateId !== null) scope.cityId = null;
  if (localityId !== null) scope.localityId = localityId;
  if (scenarioId !== null) scope.scenarioId = scenarioId;
  if (reportRecordId !== null) scope.reportRecordId = reportRecordId;
  return { active, scope };
}

export function App() {
  const [initialUrlState] = useState(readUrlGeoState);
  const [active, setActive] = useState<NavModule>(initialUrlState.active);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [betaBannerDismissed, setBetaBannerDismissed] = useState(false);
  const [geo, setGeo] = useState<GeoHierarchy | null>(null);
  const [compareIds, setCompareIds] = useState<number[]>([]);
  const [navScope, setNavScope] = useState<NavigateScope>(initialUrlState.scope);
  const [preferences, setPreferences] = useState<UserPreferences | null>(null);
  const [unreadNotifications, setUnreadNotifications] = useState<number>(0);

  const handleToggleCompare = (locId: number) => {
    setCompareIds((prev) => {
      if (prev.includes(locId)) return prev.filter((id) => id !== locId);
      if (prev.length >= 3) return prev;
      return [...prev, locId];
    });
  };
  const [user, setUser] = useState<AuthUser | null>(() => {
    try {
      const raw = localStorage.getItem("prophecy_user");
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  });
  const [showAuthModal, setShowAuthModal] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [authError, setAuthError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<GeoHierarchy>("/market/states").then(setGeo).catch(() => {});
  }, []);

  const refreshPreferences = useCallback(() => {
    if (!user) {
      setPreferences(null);
      return;
    }
    apiFetch<UserPreferences>("/workspace/preferences")
      .then((prefs) => {
        setPreferences(prefs);
        if (prefs.default_city_id && navScope.stateId == null && !("cityId" in navScope)) {
          setNavScope((prev) => ({
            ...prev,
            cityId: prefs.default_city_id,
            localityId: prefs.default_locality_id,
          }));
        }
      })
      .catch(() => {});
  }, [user]);

  useEffect(() => {
    refreshPreferences();
  }, [refreshPreferences]);

  useEffect(() => {
    if (!user) {
      setUnreadNotifications(0);
      return;
    }
    apiFetch<{ unread_count: number }>("/notifications/unread-count")
      .then((res) => setUnreadNotifications(res.unread_count || 0))
      .catch(() => {});
  }, [user?.id, active]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setSidebarOpen(false);
        setShowAuthModal(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    if (active === "overview") params.delete("module");
    else params.set("module", active);

    const setOrDel = (key: string, val: number | null | undefined) => {
      if (val != null && val > 0) params.set(key, String(val));
      else params.delete(key);
    };
    setOrDel("state_id", navScope.stateId);
    setOrDel("city_id", navScope.cityId);
    setOrDel("locality_id", navScope.localityId);
    setOrDel("scenario_id", navScope.scenarioId);
    setOrDel("report_id", navScope.reportRecordId);

    const qs = params.toString();
    const nextUrl = `${window.location.pathname}${qs ? `?${qs}` : ""}${window.location.hash}`;
    const currentUrl = `${window.location.pathname}${window.location.search}${window.location.hash}`;
    if (nextUrl !== currentUrl) {
      window.history.replaceState(null, "", nextUrl);
    }
  }, [active, navScope]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const onPopState = () => {
      const parsed = readUrlGeoState();
      setActive(parsed.active);
      setNavScope(parsed.scope);
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  const navigateTo = useCallback((target: NavModule, scope?: NavigateScope) => {
    if (scope) {
      setNavScope((prev) => ({ ...prev, ...scope }));
    }
    setActive(target);
    setSidebarOpen(false);
  }, []);

  const updateGeoScope = useCallback((partial: NavigateScope) => {
    setNavScope((prev) => ({ ...prev, ...partial }));
  }, []);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthError(null);
    try {
      const res = await apiFetch<{ access_token: string; user: AuthUser }>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      setStoredAuth(res.access_token, res.user);
      setUser(res.user);
      setEmail("");
      setPassword("");
      setShowAuthModal(false);
    } catch (err) {
      setAuthError((err as Error).message);
    }
  };

  const handleLogout = () => {
    setStoredAuth(null, null);
    setUser(null);
    setPreferences(null);
    setEmail("");
    setPassword("");
  };

  const hasExplicitGeo = navScope.stateId != null || "cityId" in navScope;
  const effectiveStateId = navScope.stateId ?? null;
  const effectiveCityId = hasExplicitGeo ? (navScope.cityId ?? null) : (preferences?.default_city_id ?? null);
  const effectiveLocalityId = hasExplicitGeo ? (navScope.localityId ?? null) : (preferences?.default_locality_id ?? null);

  const renderModule = () => {
    switch (active) {
      case "overview":
        return <OverviewModule user={user} geo={geo} preferences={preferences} onNavigate={navigateTo} />;
      case "market":
        return (
          <MarketIntelligenceModule
            geo={geo}
            initialStateId={effectiveStateId}
            initialCityId={effectiveCityId}
            initialLocalityId={effectiveLocalityId}
            onScopeChange={updateGeoScope}
          />
        );
      case "forecasting":
        return (
          <PriceForecastingModule
            geo={geo}
            initialStateId={effectiveStateId}
            initialCityId={effectiveCityId}
            initialLocalityId={effectiveLocalityId}
            onScopeChange={updateGeoScope}
          />
        );
      case "valuation":
        return (
          <PropertyValuationModule
            geo={geo}
            initialStateId={effectiveStateId}
            initialCityId={effectiveCityId}
            initialLocalityId={effectiveLocalityId}
            onScopeChange={updateGeoScope}
          />
        );
      case "investment":
        return (
          <InvestmentYieldModule
            geo={geo}
            initialStateId={effectiveStateId}
            initialCityId={effectiveCityId}
            initialLocalityId={effectiveLocalityId}
            onScopeChange={updateGeoScope}
          />
        );
      case "simulation":
        return (
          <MarketSimulationModule
            user={user}
            geo={geo}
            initialStateId={effectiveStateId}
            initialCityId={effectiveCityId}
            initialLocalityId={effectiveLocalityId}
            initialScenarioId={navScope.scenarioId ?? null}
            onScopeChange={updateGeoScope}
          />
        );
      case "explorer":
        return (
          <LocalityExplorerModule
            user={user}
            geo={geo}
            compareIds={compareIds}
            initialStateId={effectiveStateId}
            initialCityId={effectiveCityId}
            initialLocalityId={effectiveLocalityId}
            onScopeChange={updateGeoScope}
            onToggleCompare={handleToggleCompare}
            onOpenCompare={() => setActive("compare")}
            onOpenInvestment={(cityId, localityId) => navigateTo("investment", { cityId, localityId })}
          />
        );
      case "compare":
        return (
          <LocalityComparisonModule
            geo={geo}
            selectedIds={compareIds}
            onChangeIds={setCompareIds}
          />
        );
      case "surveillance":
        return (
          <MarketSurveillanceModule
            user={user}
            geo={geo}
            initialStateId={effectiveStateId}
            initialCityId={effectiveCityId}
            onScopeChange={updateGeoScope}
          />
        );
      case "news":
        return <NewsInfraModule />;
      case "assistant":
        return (
          <AIAssistantModule
            user={user}
            geo={geo}
            initialReportRecordId={navScope.reportRecordId ?? null}
          />
        );
      case "alerts":
        return <AlertsModule geo={geo} user={user} onNavigate={navigateTo} />;
      case "data_reliability":
        return <DataReliabilityModule user={user} />;
      case "model_performance":
        return <ModelPerformanceModule user={user} geo={geo} />;
      case "automation":
        return <AutomationModule user={user} />;
      case "settings":
        return (
          <SettingsModule
            user={user}
            geo={geo}
            preferences={preferences}
            onPreferencesUpdated={(p) => setPreferences(p)}
            onNavigate={navigateTo}
          />
        );
    }
  };

  return (
    <div
      className="min-h-screen bg-navy-950 text-slate-100 flex"
      data-theme={preferences?.preferred_theme || "navy"}
      data-density={preferences?.compact_density ? "compact" : "comfortable"}
    >
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:px-3 focus:py-1.5 focus:rounded focus:bg-teal-600 focus:text-white focus:text-xs focus:font-semibold"
      >
        Skip to main content
      </a>

      {/* Mobile Sidebar Backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 bg-black/60 z-30 lg:hidden"
          onClick={() => setSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Left Navigation Sidebar */}
      <aside
        id="primary-sidebar"
        className={`fixed lg:static inset-y-0 left-0 z-40 w-64 bg-navy-900 border-r border-slate-800/90 flex flex-col transition-transform duration-200 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
        }`}
      >
        <div className="h-14 px-4 border-b border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-7 h-7 rounded bg-teal-600/20 border border-teal-500/40 flex items-center justify-center text-teal-400">
              <Activity className="w-4 h-4" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-wider text-slate-50">PROPHECY AI</div>
              <div className="text-[10px] text-slate-400 tracking-wide">INDIA REAL ESTATE INTEL</div>
            </div>
          </div>
          <button
            onClick={() => setSidebarOpen(false)}
            className="lg:hidden text-slate-400 hover:text-slate-100 p-1 rounded"
            aria-label="Close navigation menu"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <nav className="flex-1 p-3 space-y-1 overflow-y-auto" aria-label="Main Navigation">
          {NAV_ITEMS.map((item) => {
            const isActive = active === item.id;
            return (
              <button
                key={item.id}
                type="button"
                aria-current={isActive ? "page" : undefined}
                onClick={() => {
                  setActive(item.id);
                  setSidebarOpen(false);
                }}
                className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-md text-xs font-medium transition ${
                  isActive
                    ? "bg-teal-500/15 text-teal-300 border border-teal-500/30"
                    : "text-slate-300 hover:bg-navy-800 hover:text-slate-100 border border-transparent"
                }`}
              >
                <span className={isActive ? "text-teal-400" : "text-slate-400"}>{item.icon}</span>
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="p-3 border-t border-slate-800 text-[11px] text-slate-400 space-y-1">
          <div className="font-medium text-slate-300">89 Cities | Beta Demo</div>
          <div>Synthetic baseline + official macro indices</div>
        </div>
      </aside>

      {/* Main Content Shell */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 bg-navy-900/90 backdrop-blur border-b border-slate-800 px-4 flex items-center justify-between gap-3 sticky top-0 z-20">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              className="lg:hidden p-1.5 rounded bg-navy-800 text-slate-300"
              aria-label="Open menu"
              aria-expanded={sidebarOpen}
              aria-controls="primary-sidebar"
            >
              <Menu className="w-4 h-4" />
            </button>
            <div className="hidden sm:flex items-center gap-2 text-xs text-slate-400">
              <span>Module:</span>
              <span className="text-slate-100 font-medium">
                {NAV_ITEMS.find((n) => n.id === active)?.label}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            {user && (
              <button
                type="button"
                onClick={() => setActive("alerts")}
                aria-label="Open Notification Centre"
                className="px-2 py-1 rounded bg-navy-800 border border-slate-700 hover:border-amber-500/50 text-xs text-slate-200 inline-flex items-center gap-1.5"
              >
                <Bell className={`w-3.5 h-3.5 ${unreadNotifications > 0 ? "text-amber-400" : "text-slate-400"}`} />
                <span className="tabular-nums">{unreadNotifications}</span>
              </button>
            )}
            <Badge label="SYNTHETIC DEMO MODE" tone="amber" />
            {user ? (
              <div className="flex items-center gap-2">
                <span className="hidden md:inline text-xs text-slate-300 font-mono">
                  {user.email} ({user.role})
                </span>
                <button
                  type="button"
                  onClick={handleLogout}
                  className="px-2.5 py-1 rounded bg-navy-800 hover:bg-slate-700 text-xs text-slate-200 flex items-center gap-1"
                >
                  <LogOut className="w-3.5 h-3.5" /> Sign Out
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => setShowAuthModal(true)}
                className="px-3 py-1 rounded bg-teal-600 hover:bg-teal-500 text-xs font-medium text-white flex items-center gap-1.5"
              >
                <LogIn className="w-3.5 h-3.5" /> Sign In
              </button>
            )}
          </div>
        </header>

        <main id="main-content" className="flex-1 p-4 sm:p-6 max-w-7xl w-full mx-auto">
          {!betaBannerDismissed && (
            <div
              role="region"
              aria-label="Public Demo Notice"
              className="mb-4 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3.5 py-2.5 text-xs text-amber-100 flex items-start justify-between gap-3"
            >
              <div>
                <span className="font-semibold text-amber-300">Public Beta Demo (₹0 Hosting):</span>{" "}
                Unit-level valuations and NCR locality trends run on a{" "}
                <span className="font-medium">synthetic demonstration baseline</span>;{" "}
                <span className="font-medium">0/89 cities</span> currently hold verified property-level model readiness
                (RBI DBIE &amp; MoSPI are aggregate official series only, and scenario simulations are hypothetical).
                Anonymous browsing is read-only, and initial API responses after idle may take 30–60s.
              </div>
              <button
                type="button"
                onClick={() => setBetaBannerDismissed(true)}
                className="text-amber-300 hover:text-amber-100 shrink-0 p-0.5 rounded"
                aria-label="Dismiss public beta notice"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          )}
          <ErrorBoundary>
            <Suspense
              fallback={
                <div role="status" aria-live="polite" className="p-6 text-xs text-slate-400 animate-pulse">
                  Loading {NAV_ITEMS.find((n) => n.id === active)?.label || "module"}...
                </div>
              }
            >
              {renderModule()}
            </Suspense>
          </ErrorBoundary>
        </main>
      </div>

      {/* Sign In Modal */}
      {showAuthModal && (
        <div
          className="fixed inset-0 bg-black/70 z-50 flex items-center justify-center p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="auth-modal-title"
        >
          <form
            onSubmit={handleLogin}
            className="w-full max-w-sm bg-navy-900 border border-slate-700 rounded-lg p-5 space-y-3 text-xs"
          >
            <div className="flex items-center justify-between">
              <h2 id="auth-modal-title" className="text-sm font-semibold text-slate-100">
                Sign In to PROPHECY AI
              </h2>
              <button
                type="button"
                aria-label="Close sign in dialog"
                onClick={() => setShowAuthModal(false)}
                className="text-slate-400 hover:text-slate-200"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div>
              <label htmlFor="auth-email" className="block text-slate-400 mb-1">Email</label>
              <input
                id="auth-email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100"
                required
              />
            </div>
            <div>
              <label htmlFor="auth-password" className="block text-slate-400 mb-1">Password</label>
              <input
                id="auth-password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100"
                required
              />
            </div>
            {import.meta.env.DEV &&
              import.meta.env.VITE_DEV_DEMO_EMAIL &&
              import.meta.env.VITE_DEV_DEMO_PASSWORD && (
                <div className="flex gap-1.5 flex-wrap">
                  <button
                    type="button"
                    onClick={() => {
                      setEmail(String(import.meta.env.VITE_DEV_DEMO_EMAIL));
                      setPassword(String(import.meta.env.VITE_DEV_DEMO_PASSWORD));
                    }}
                    className="px-2 py-1 rounded bg-navy-800 text-[11px] text-teal-300"
                  >
                    Fill Dev Account
                  </button>
                </div>
              )}
            {authError && <div role="alert" className="text-rose-300">{authError}</div>}
            <button type="submit" className="w-full py-2 rounded bg-teal-600 hover:bg-teal-500 text-white font-medium">
              Authenticate
            </button>
          </form>
        </div>
      )}
    </div>
  );
}

export default App;
