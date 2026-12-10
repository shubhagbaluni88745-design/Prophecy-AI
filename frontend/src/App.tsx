import React, { useEffect, useState } from "react";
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
import { AIAssistantModule } from "./modules/AIAssistantModule";
import { AlertsModule } from "./modules/AlertsModule";
import { DataReliabilityModule } from "./modules/DataReliabilityModule";
import { InvestmentYieldModule } from "./modules/InvestmentYieldModule";
import { LocalityComparisonModule } from "./modules/LocalityComparisonModule";
import { LocalityExplorerModule } from "./modules/LocalityExplorerModule";
import { MarketIntelligenceModule } from "./modules/MarketIntelligenceModule";
import { MarketSimulationModule } from "./modules/MarketSimulationModule";
import { MarketSurveillanceModule } from "./modules/MarketSurveillanceModule";
import { ModelPerformanceModule } from "./modules/ModelPerformanceModule";
import { NewsInfraModule } from "./modules/NewsInfraModule";
import { OverviewModule } from "./modules/OverviewModule";
import { PriceForecastingModule } from "./modules/PriceForecastingModule";
import { PropertyValuationModule } from "./modules/PropertyValuationModule";
import { SettingsModule } from "./modules/SettingsModule";
import { AuthUser, GeoHierarchy, NavModule } from "./types/api";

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
  { id: "settings", label: "Settings", icon: <Settings className="w-4 h-4" /> },
];

export function App() {
  const [active, setActive] = useState<NavModule>("overview");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [geo, setGeo] = useState<GeoHierarchy | null>(null);
  const [compareIds, setCompareIds] = useState<number[]>([]);
  const [investmentScope, setInvestmentScope] = useState<{ cityId: number | null; localityId: number | null }>({
    cityId: null,
    localityId: null,
  });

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
  const [email, setEmail] = useState("analyst@prophecy.ai");
  const [password, setPassword] = useState("ProphecyAnalyst!2026");
  const [authError, setAuthError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<GeoHierarchy>("/market/states").then(setGeo).catch(() => {});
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
      setShowAuthModal(false);
    } catch (err) {
      setAuthError((err as Error).message);
    }
  };

  const handleLogout = () => {
    setStoredAuth(null, null);
    setUser(null);
  };

  const renderModule = () => {
    switch (active) {
      case "overview":
        return <OverviewModule />;
      case "market":
        return <MarketIntelligenceModule geo={geo} />;
      case "forecasting":
        return <PriceForecastingModule geo={geo} />;
      case "valuation":
        return <PropertyValuationModule geo={geo} />;
      case "investment":
        return (
          <InvestmentYieldModule
            geo={geo}
            initialCityId={investmentScope.cityId}
            initialLocalityId={investmentScope.localityId}
          />
        );
      case "simulation":
        return <MarketSimulationModule user={user} geo={geo} />;
      case "explorer":
        return (
          <LocalityExplorerModule
            geo={geo}
            compareIds={compareIds}
            onToggleCompare={handleToggleCompare}
            onOpenCompare={() => setActive("compare")}
            onOpenInvestment={(cityId, localityId) => {
              setInvestmentScope({ cityId, localityId });
              setActive("investment");
            }}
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
        return <MarketSurveillanceModule user={user} geo={geo} />;
      case "news":
        return <NewsInfraModule />;
      case "assistant":
        return <AIAssistantModule user={user} geo={geo} />;
      case "alerts":
        return <AlertsModule geo={geo} user={user} />;
      case "data_reliability":
        return <DataReliabilityModule user={user} />;
      case "model_performance":
        return <ModelPerformanceModule user={user} geo={geo} />;
      case "settings":
        return <SettingsModule user={user} />;
    }
  };

  return (
    <div className="min-h-screen bg-navy-950 text-slate-100 flex">
      {/* Mobile Sidebar Backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 bg-black/60 z-30 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Left Navigation Sidebar */}
      <aside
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
          <button onClick={() => setSidebarOpen(false)} className="lg:hidden text-slate-400">
            <X className="w-4 h-4" />
          </button>
        </div>

        <nav className="flex-1 p-3 space-y-1 overflow-y-auto" aria-label="Main Navigation">
          {NAV_ITEMS.map((item) => {
            const isActive = active === item.id;
            return (
              <button
                key={item.id}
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
          <div className="font-medium text-slate-300">Pilot: Delhi NCR</div>
          <div>India-wide hierarchy ready</div>
        </div>
      </aside>

      {/* Main Content Shell */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 bg-navy-900/90 backdrop-blur border-b border-slate-800 px-4 flex items-center justify-between gap-3 sticky top-0 z-20">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setSidebarOpen(true)}
              className="lg:hidden p-1.5 rounded bg-navy-800 text-slate-300"
              aria-label="Open menu"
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
            <Badge label="SYNTHETIC DEMO MODE" tone="amber" />
            {user ? (
              <div className="flex items-center gap-2">
                <span className="hidden md:inline text-xs text-slate-300 font-mono">
                  {user.email} ({user.role})
                </span>
                <button
                  onClick={handleLogout}
                  className="px-2.5 py-1 rounded bg-navy-800 hover:bg-slate-700 text-xs text-slate-200 flex items-center gap-1"
                >
                  <LogOut className="w-3.5 h-3.5" /> Sign Out
                </button>
              </div>
            ) : (
              <button
                onClick={() => setShowAuthModal(true)}
                className="px-3 py-1 rounded bg-teal-600 hover:bg-teal-500 text-xs font-medium text-white flex items-center gap-1.5"
              >
                <LogIn className="w-3.5 h-3.5" /> Sign In
              </button>
            )}
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 max-w-7xl w-full mx-auto">{renderModule()}</main>
      </div>

      {/* Sign In Modal */}
      {showAuthModal && (
        <div className="fixed inset-0 bg-black/70 z-50 flex items-center justify-center p-4">
          <form
            onSubmit={handleLogin}
            className="w-full max-w-sm bg-navy-900 border border-slate-700 rounded-lg p-5 space-y-3 text-xs"
          >
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-100">Sign In to PROPHECY AI</h2>
              <button type="button" onClick={() => setShowAuthModal(false)} className="text-slate-400">
                <X className="w-4 h-4" />
              </button>
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Email</label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100"
                required
              />
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Password</label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100"
                required
              />
            </div>
            <div className="flex gap-1.5 flex-wrap">
              <button
                type="button"
                onClick={() => {
                  setEmail("analyst@prophecy.ai");
                  setPassword("ProphecyAnalyst!2026");
                }}
                className="px-2 py-1 rounded bg-navy-800 text-[11px] text-teal-300"
              >
                Use Demo Analyst
              </button>
              <button
                type="button"
                onClick={() => {
                  setEmail("admin@prophecy.ai");
                  setPassword("ProphecyAdmin!2026");
                }}
                className="px-2 py-1 rounded bg-navy-800 text-[11px] text-sky-300"
              >
                Use Demo Admin
              </button>
            </div>
            {authError && <div className="text-rose-300">{authError}</div>}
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
