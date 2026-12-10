import { AlertCircle, AlertTriangle, CheckCircle2, Flame, OctagonX } from "lucide-react";
import { RISK_LEVEL_META } from "../lib/risk";
import type { RiskLevelValue } from "../types/api";

interface RiskChipProps {
  level: RiskLevelValue;
  compact?: boolean;
}

const ICONS = {
  0: CheckCircle2,
  1: AlertCircle,
  2: AlertTriangle,
  3: Flame,
  4: OctagonX,
} as const;

export function RiskChip({ level, compact = false }: RiskChipProps) {
  const meta = RISK_LEVEL_META[level];
  const Icon = ICONS[level];
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-semibold ${meta.bgClass} ${meta.textClass} ${meta.borderClass}`}
      aria-label={`Risk level: ${meta.label}`}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>{compact ? meta.shortLabel : meta.label}</span>
    </span>
  );
}
