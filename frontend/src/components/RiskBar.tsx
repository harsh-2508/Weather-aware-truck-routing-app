import { buildRiskBarSegments } from "../lib/risk";
import type { RouteSummary } from "../types/api";

interface RiskBarProps {
  summary: RouteSummary;
}

export function RiskBar({ summary }: RiskBarProps) {
  const segments = buildRiskBarSegments(summary);

  return (
    <div>
      <div
        className="flex h-2.5 w-full overflow-hidden rounded-full bg-slate-200"
        role="img"
        aria-label={segments.map((s) => `${s.label}: ${s.miles.toFixed(0)} mi`).join(", ")}
      >
        {segments.map((seg) => (
          <div
            key={seg.key}
            style={{ width: `${seg.percent}%`, backgroundColor: seg.colorHex }}
            title={`${seg.label}: ${seg.miles.toFixed(1)} mi (${seg.percent.toFixed(0)}%)`}
          />
        ))}
      </div>
      <div className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-slate-600">
        {segments.map((seg) => (
          <span key={seg.key} className="inline-flex items-center gap-1">
            <span
              className="inline-block h-2 w-2 rounded-full"
              style={{ backgroundColor: seg.colorHex }}
              aria-hidden="true"
            />
            {seg.label} {seg.miles.toFixed(0)} mi
          </span>
        ))}
      </div>
    </div>
  );
}
