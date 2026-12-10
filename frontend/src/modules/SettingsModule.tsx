import React, { useEffect, useState } from "react";
import { Shield, KeyRound } from "lucide-react";
import { apiFetch } from "../api/client";
import { Badge } from "../components/Badge";
import { AuthUser } from "../types/api";

export const SettingsModule: React.FC<{ user: AuthUser | null }> = ({ user }) => {
  const [health, setHealth] = useState<{ status: string; database_connected: boolean; demonstration_mode: boolean; version: string } | null>(null);

  useEffect(() => {
    fetch("/health")
      .then((r) => r.json())
      .then(setHealth)
      .catch(() => {});
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-50">Platform Settings & Security</h1>
        <p className="text-xs text-slate-400">Runtime mode, DPDP data-minimization posture & external credential requirements</p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
        <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-2.5">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
            <Shield className="w-4 h-4 text-teal-400" /> Runtime & Security Posture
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
            Personal data minimization (DPDP framework): Only essential account identifiers are stored;
            PII is redacted from structured logs, and all market analytics operate on aggregated or synthetic records.
          </div>
        </div>

        <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-2.5">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
            <KeyRound className="w-4 h-4 text-sky-400" /> External Integration Keys (.env)
          </div>
          <ul className="space-y-1.5 text-slate-300">
            <li>• <code className="text-teal-300">DATA_GOV_IN_API_KEY</code> — Open Government Data India API access.</li>
            <li>• <code className="text-teal-300">LICENSED_LISTINGS_API_URL</code> & <code className="text-teal-300">LICENSED_LISTINGS_API_KEY</code> — Contracted portal listing feeds.</li>
            <li>• <code className="text-teal-300">LLM_PROVIDER</code> & <code className="text-teal-300">LLM_API_KEY</code> — Optional Gemini / OpenAI synthesis on top of deterministic backend tools.</li>
            <li>• <code className="text-teal-300">DATABASE_URL</code> — PostgreSQL + PostGIS connection string for production/Docker.</li>
          </ul>
        </div>
      </div>
    </div>
  );
};
