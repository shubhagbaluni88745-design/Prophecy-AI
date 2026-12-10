import React from "react";

interface BadgeProps {
  label: string;
  tone?: "teal" | "amber" | "rose" | "slate" | "emerald" | "sky";
}

const TONE_CLASSES: Record<NonNullable<BadgeProps["tone"]>, string> = {
  teal: "bg-teal-500/10 text-teal-300 border-teal-500/30",
  emerald: "bg-emerald-500/10 text-emerald-300 border-emerald-500/30",
  amber: "bg-amber-500/10 text-amber-300 border-amber-500/30",
  rose: "bg-rose-500/10 text-rose-300 border-rose-500/30",
  sky: "bg-sky-500/10 text-sky-300 border-sky-500/30",
  slate: "bg-slate-700/40 text-slate-300 border-slate-600/50",
};

export const Badge: React.FC<BadgeProps> = ({ label, tone = "slate" }) => (
  <span
    className={`inline-flex items-center px-2 py-0.5 rounded text-[11px] font-medium border tracking-wide ${TONE_CLASSES[tone]}`}
  >
    {label}
  </span>
);

export const OriginBadge: React.FC<{ origin?: string | null; isSynthetic?: boolean }> = ({
  origin,
  isSynthetic,
}) => {
  if (isSynthetic || origin === "synthetic_demo" || origin === "pilot_synthetic") {
    return <Badge label="SYNTHETIC DEMO" tone="amber" />;
  }
  if (origin === "rss_feed" || origin === "rss_syndicated") {
    return <Badge label="SYNDICATED RSS" tone="sky" />;
  }
  if (origin === "curated_public_reference") {
    return <Badge label="PUBLIC REF" tone="sky" />;
  }
  if (origin === "observed" || origin === "connected") {
    return <Badge label="OBSERVED" tone="emerald" />;
  }
  return <Badge label={(origin || "UNVERIFIED").toUpperCase()} tone="slate" />;
};
