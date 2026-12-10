import { useRef, useState } from "react";
import { useVirtualizer } from "@tanstack/react-virtual";
import { ChevronDown, ChevronRight, MapPin } from "lucide-react";
import { formatLocalTimestamp } from "../lib/format";
import type { Checkpoint } from "../types/api";
import { RiskChip } from "./RiskChip";

interface CheckpointTableProps {
  checkpoints: Checkpoint[];
  selectedIndex: number | null;
  onSelectCheckpoint: (checkpoint: Checkpoint) => void;
}

export function CheckpointTable({
  checkpoints,
  selectedIndex,
  onSelectCheckpoint,
}: CheckpointTableProps) {
  const parentRef = useRef<HTMLDivElement>(null);
  const [expandedIndex, setExpandedIndex] = useState<number | null>(null);

  const rowVirtualizer = useVirtualizer({
    count: checkpoints.length,
    getScrollElement: () => parentRef.current,
    estimateSize: (index) => (expandedIndex === index ? 112 : 68),
    overscan: 6,
  });

  if (checkpoints.length === 0) {
    return null;
  }

  return (
    <section aria-label="Route checkpoints" className="rounded-xl border border-slate-200 bg-white">
      <div className="flex items-center justify-between border-b border-slate-200 px-3.5 py-2.5">
        <h3 className="text-xs font-bold uppercase tracking-wide text-slate-700">
          Checkpoints ({checkpoints.length})
        </h3>
        <span className="text-[11px] text-slate-500">Click row to fly on map</span>
      </div>

      <div ref={parentRef} className="max-h-[360px] overflow-y-auto">
        <div
          style={{
            height: `${rowVirtualizer.getTotalSize()}px`,
            width: "100%",
            position: "relative",
          }}
        >
          {rowVirtualizer.getVirtualItems().map((virtualRow) => {
            const cp = checkpoints[virtualRow.index]!;
            const isSelected = selectedIndex === cp.index;
            const isExpanded = expandedIndex === cp.index;
            const hasReasons = cp.risk.reasons.length > 0;

            return (
              <div
                key={cp.index}
                data-index={virtualRow.index}
                ref={rowVirtualizer.measureElement}
                style={{
                  position: "absolute",
                  top: 0,
                  left: 0,
                  width: "100%",
                  transform: `translateY(${virtualRow.start}px)`,
                }}
                className={`border-b border-slate-100 px-3 py-2 text-xs transition-colors ${
                  isSelected ? "bg-sky-50/80" : "hover:bg-slate-50"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <button
                    type="button"
                    onClick={() => onSelectCheckpoint(cp)}
                    className="flex min-w-0 flex-1 items-center gap-2 text-left"
                  >
                    <MapPin
                      className={`h-3.5 w-3.5 shrink-0 ${
                        isSelected ? "text-sky-700" : "text-slate-400"
                      }`}
                      aria-hidden="true"
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-slate-900">Mile {cp.mile.toFixed(0)}</span>
                        <span className="truncate text-[11px] text-slate-600">
                          {formatLocalTimestamp(cp.eta_local, cp.tz)}
                        </span>
                        {cp.weather.extrapolated && (
                          <span className="rounded bg-amber-100 px-1 py-0.5 text-[10px] font-semibold text-amber-900">
                            Extrap.
                          </span>
                        )}
                      </div>
                      <p className="mt-0.5 text-[11px] text-slate-600">
                        Wind {cp.weather.wind_mph.toFixed(0)} mph (gust{" "}
                        {cp.weather.gust_mph.toFixed(0)}) · Rain {cp.weather.rain_in_hr.toFixed(2)}{" "}
                        in/hr · Snow {cp.weather.snow_in_hr.toFixed(2)} in/hr
                      </p>
                    </div>
                  </button>

                  <div className="flex shrink-0 items-center gap-1.5">
                    <RiskChip level={cp.risk.level} compact />
                    {hasReasons && (
                      <button
                        type="button"
                        aria-expanded={isExpanded}
                        aria-label={`Toggle risk details for mile ${cp.mile.toFixed(0)}`}
                        onClick={() => setExpandedIndex(isExpanded ? null : cp.index)}
                        className="rounded p-1 text-slate-500 hover:bg-slate-200/70 hover:text-slate-800"
                      >
                        {isExpanded ? (
                          <ChevronDown className="h-3.5 w-3.5" />
                        ) : (
                          <ChevronRight className="h-3.5 w-3.5" />
                        )}
                      </button>
                    )}
                  </div>
                </div>

                {isExpanded && hasReasons && (
                  <ul className="mt-1.5 space-y-0.5 rounded-md bg-slate-100 px-2.5 py-1.5 text-[11px] text-slate-800">
                    {cp.risk.reasons.map((reason, rIdx) => (
                      <li key={rIdx}>• {reason}</li>
                    ))}
                  </ul>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
