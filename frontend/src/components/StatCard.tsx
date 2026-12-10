import React from "react";

interface StatCardProps {
  title: string;
  value: string | number;
  subtitle?: string;
  badge?: React.ReactNode;
  icon?: React.ReactNode;
}

export const StatCard: React.FC<StatCardProps> = ({ title, value, subtitle, badge, icon }) => (
  <div className="bg-navy-900 border border-slate-800/90 rounded-lg p-4 flex flex-col justify-between">
    <div className="flex items-start justify-between gap-2">
      <span className="text-xs font-medium uppercase tracking-wider text-slate-400">{title}</span>
      {icon && <span className="text-teal-400">{icon}</span>}
    </div>
    <div className="mt-2 flex items-baseline justify-between gap-2">
      <div className="text-2xl font-semibold text-slate-50 tabular-nums">{value}</div>
      {badge}
    </div>
    {subtitle && <div className="mt-1.5 text-xs text-slate-400">{subtitle}</div>}
  </div>
);
