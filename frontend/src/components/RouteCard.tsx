import { AlertTriangle, Award, Clock, Shield } from "lucide-react";
import { formatDurationSeconds, formatLocalTimestamp } from "../lib/format";
import type { AnalyzedRoute } from "../types/api";
import { RiskBar } from "./RiskBar";
import { RiskChip } from "./RiskChip";

interface RouteCardProps {
  route: AnalyzedRoute;
  isSelected: boolean;
  isRecommended: boolean;
  isFastest: boolean;
  isLowestRisk: boolean;
  onSelect: () => void;
}

export function RouteCard({
  route,
  isSelected,
  isRecommended,
  isFastest,
  isLowestRisk,
  onSelect,
}: RouteCardProps) {
  const { summary } = route;

  return (
    <button
      type="button"
      onClick={onSelect}
      aria-pressed={isSelected}
      className={`w-full rounded-xl border p-3.5 text-left transition-all ${
        isSelected
          ? "border-slate-900 bg-white ring-2 ring-slate-900/15 shadow-sm"
          : "border-slate-200 bg-white hover:border-slate-300"
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-sm font-bold text-slate-900">{route.label}</span>
            <RiskChip level={summary.max_risk} />
          </div>
          <p className="mt-0.5 truncate text-xs text-slate-600" title={route.via}>
            via {route.via}
          </p>
        </div>
        <div className="shrink-0 text-right">
          <p className="text-sm font-bold text-slate-900">
            {formatDurationSeconds(route.duration_s)}
          </p>
          <p className="text-xs text-slate-600">{route.distance_mi.toFixed(0)} mi</p>
        </div>
      </div>

      <div className="mt-2 flex flex-wrap gap-1.5">
        {isRecommended && (
          <span className="inline-flex items-center gap-1 rounded-md bg-emerald-100 px-2 py-0.5 text-[11px] font-semibold text-emerald-900">
            <Award className="h-3 w-3" aria-hidden="true" /> Recommended
          </span>
        )}
        {isFastest && (
          <span className="inline-flex items-center gap-1 rounded-md bg-sky-100 px-2 py-0.5 text-[11px] font-semibold text-sky-900">
            <Clock className="h-3 w-3" aria-hidden="true" /> Fastest
          </span>
        )}
        {isLowestRisk && (
          <span className="inline-flex items-center gap-1 rounded-md bg-indigo-100 px-2 py-0.5 text-[11px] font-semibold text-indigo-900">
            <Shield className="h-3 w-3" aria-hidden="true" /> Lowest Risk
          </span>
        )}
        {summary.has_no_travel && (
          <span className="inline-flex items-center gap-1 rounded-md bg-rose-900 px-2 py-0.5 text-[11px] font-semibold text-white">
            <AlertTriangle className="h-3 w-3" aria-hidden="true" /> No Travel Warning
          </span>
        )}
      </div>

      <div className="mt-2.5 grid grid-cols-2 gap-2 rounded-lg bg-slate-50 px-2.5 py-1.5 text-[11px] text-slate-700">
        <div>
          <span className="block text-[10px] uppercase tracking-wide text-slate-500">Depart</span>
          <span className="font-medium">{formatLocalTimestamp(route.depart_local)}</span>
        </div>
        <div>
          <span className="block text-[10px] uppercase tracking-wide text-slate-500">Arrive</span>
          <span className="font-medium">{formatLocalTimestamp(route.arrive_local)}</span>
        </div>
      </div>

      <div className="mt-2.5">
        <RiskBar summary={summary} />
      </div>

      <div className="mt-2 flex items-center justify-between text-xs text-slate-600">
        <span>
          Worst: <strong className="text-slate-800">{summary.worst_condition}</strong> (mi{" "}
          {summary.worst_checkpoint_mile.toFixed(0)})
        </span>
        <span>Avg risk: {summary.avg_risk.toFixed(2)}</span>
      </div>
    </button>
  );
}
