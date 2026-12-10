import { useEffect, useRef, useState } from "react";
import { Eye, EyeOff, Pause, Play } from "lucide-react";
import { formatSliderHourLabel } from "../../lib/format";
import type { HeatmapMetric } from "./heatmapLayers";

interface TimeSliderProps {
  baseTimeUtcIso: string;
  maxHour: number;
  visible: boolean;
  metric: HeatmapMetric;
  isLoading: boolean;
  onToggleVisible: () => void;
  onMetricChange: (metric: HeatmapMetric) => void;
  onHourScrub: (hour: number) => void;
}

const METRIC_OPTIONS: readonly { value: HeatmapMetric; label: string }[] = [
  { value: "overall", label: "Overall" },
  { value: "wind", label: "Wind" },
  { value: "rain", label: "Rain" },
  { value: "snow", label: "Snow" },
];

export function TimeSlider({
  baseTimeUtcIso,
  maxHour,
  visible,
  metric,
  isLoading,
  onToggleVisible,
  onMetricChange,
  onHourScrub,
}: TimeSliderProps) {
  const rangeRef = useRef<HTMLInputElement>(null);
  const labelRef = useRef<HTMLSpanElement>(null);
  const hourRef = useRef(0);
  const [playing, setPlaying] = useState(false);

  const applyHourDom = (hour: number) => {
    hourRef.current = hour;
    if (rangeRef.current) {
      rangeRef.current.value = String(hour);
      rangeRef.current.setAttribute("aria-valuetext", formatSliderHourLabel(baseTimeUtcIso, hour));
    }
    if (labelRef.current) {
      labelRef.current.textContent = formatSliderHourLabel(baseTimeUtcIso, hour);
    }
    onHourScrub(hour);
  };

  useEffect(() => {
    applyHourDom(0);
    setPlaying(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [baseTimeUtcIso]);

  useEffect(() => {
    if (!playing) return;
    const timer = window.setInterval(() => {
      const next = hourRef.current >= maxHour ? 0 : hourRef.current + 1;
      applyHourDom(next);
    }, 220);
    return () => window.clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, maxHour, baseTimeUtcIso]);

  return (
    <div
      className="pointer-events-auto rounded-2xl border border-slate-200/90 bg-white/95 px-4 py-3 shadow-lg backdrop-blur"
      aria-label="Weather forecast timeline"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setPlaying((p) => !p)}
            disabled={isLoading || !visible}
            aria-label={playing ? "Pause forecast animation" : "Play forecast animation"}
            className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 bg-slate-50 text-slate-800 hover:bg-slate-100 disabled:opacity-50"
          >
            {playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
          </button>

          <div>
            <span className="block text-[10px] font-semibold uppercase tracking-wide text-slate-500">
              Corridor Weather Window (0–{maxHour}h)
            </span>
            <span ref={labelRef} className="text-xs font-bold text-slate-900">
              {formatSliderHourLabel(baseTimeUtcIso, 0)}
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <div
            role="group"
            aria-label="Heatmap weather metric"
            className="hidden sm:inline-flex rounded-lg bg-slate-100 p-0.5 text-[11px]"
          >
            {METRIC_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                onClick={() => onMetricChange(opt.value)}
                className={`rounded-md px-2 py-1 font-medium transition ${
                  metric === opt.value
                    ? "bg-white text-slate-900 shadow-sm"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={onToggleVisible}
            aria-pressed={visible}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            {visible ? (
              <>
                <Eye className="h-3.5 w-3.5" aria-hidden="true" /> Heatmap On
              </>
            ) : (
              <>
                <EyeOff className="h-3.5 w-3.5" aria-hidden="true" /> Heatmap Off
              </>
            )}
          </button>
        </div>
      </div>

      <div className="mt-2.5 flex items-center gap-3">
        <span className="text-[11px] font-medium text-slate-500">0h</span>
        <input
          ref={rangeRef}
          type="range"
          min={0}
          max={maxHour}
          step={1}
          defaultValue={0}
          disabled={isLoading || !visible}
          aria-label="Forecast hour offset"
          onInput={(e) => {
            const val = Number((e.target as HTMLInputElement).value);
            if (playing) setPlaying(false);
            applyHourDom(val);
          }}
          className="h-2 w-full cursor-pointer accent-slate-900 disabled:cursor-not-allowed disabled:opacity-50"
        />
        <span className="text-[11px] font-medium text-slate-500">+{maxHour}h</span>
      </div>
    </div>
  );
}
