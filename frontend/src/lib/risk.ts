import type { RiskLevelValue, RouteSummary } from "../types/api";

export interface RiskMeta {
  level: RiskLevelValue;
  key: "low" | "moderate" | "high" | "severe" | "no_travel";
  label: string;
  shortLabel: string;
  colorHex: string;
  bgClass: string;
  textClass: string;
  borderClass: string;
}

export const RISK_LEVEL_META: Record<RiskLevelValue, RiskMeta> = {
  0: {
    level: 0,
    key: "low",
    label: "Low",
    shortLabel: "LOW",
    colorHex: "#15803d",
    bgClass: "bg-emerald-50",
    textClass: "text-emerald-900",
    borderClass: "border-emerald-300",
  },
  1: {
    level: 1,
    key: "moderate",
    label: "Moderate",
    shortLabel: "MOD",
    colorHex: "#ca8a04",
    bgClass: "bg-amber-50",
    textClass: "text-amber-950",
    borderClass: "border-amber-300",
  },
  2: {
    level: 2,
    key: "high",
    label: "High",
    shortLabel: "HIGH",
    colorHex: "#ea580c",
    bgClass: "bg-orange-50",
    textClass: "text-orange-950",
    borderClass: "border-orange-300",
  },
  3: {
    level: 3,
    key: "severe",
    label: "Severe",
    shortLabel: "SEV",
    colorHex: "#dc2626",
    bgClass: "bg-red-50",
    textClass: "text-red-950",
    borderClass: "border-red-300",
  },
  4: {
    level: 4,
    key: "no_travel",
    label: "No Travel",
    shortLabel: "STOP",
    colorHex: "#7f1d1d",
    bgClass: "bg-rose-950",
    textClass: "text-white",
    borderClass: "border-rose-900",
  },
};

export interface RiskBarSegment {
  key: RiskMeta["key"];
  label: string;
  miles: number;
  percent: number;
  colorHex: string;
}

export function buildRiskBarSegments(summary: RouteSummary): RiskBarSegment[] {
  const total = Math.max(
    summary.distance_mi,
    Object.values(summary.miles_by_level).reduce((acc, v) => acc + v, 0),
  );
  const order: RiskLevelValue[] = [0, 1, 2, 3, 4];
  return order
    .map((lvl) => {
      const meta = RISK_LEVEL_META[lvl];
      const miles = summary.miles_by_level[meta.key] ?? 0;
      const percent = total > 0 ? (miles / total) * 100 : 0;
      return {
        key: meta.key,
        label: meta.label,
        miles,
        percent,
        colorHex: meta.colorHex,
      };
    })
    .filter((seg) => seg.miles > 0.01);
}
