import { useEffect, useState } from "react";
import { ArrowUpDown, Loader2, Navigation } from "lucide-react";
import { defaultDatetimeLocalValue, toIsoWithLocalOffset } from "../../lib/format";
import { validateTripForm, type TripFormErrors } from "../../lib/validation";
import type { AnalyzeRequest, WaypointInput } from "../../types/api";
import { LocationAutocomplete } from "./LocationAutocomplete";

interface TripFormProps {
  isLoading: boolean;
  onSubmit: (request: AnalyzeRequest) => void;
}

const INTERVALS: readonly (10 | 25 | 50)[] = [10, 25, 50];
const PROGRESS_STAGES = ["Finding routes", "Fetching weather", "Scoring"] as const;

const PRESETS: readonly {
  label: string;
  origin: WaypointInput;
  destination: WaypointInput;
}[] = [
  {
    label: "Chicago → Denver",
    origin: { label: "Chicago, Illinois, United States", lat: 41.8781, lng: -87.6298 },
    destination: { label: "Denver, Colorado, United States", lat: 39.7392, lng: -104.9903 },
  },
  {
    label: "Dallas → Atlanta",
    origin: { label: "Dallas, Texas, United States", lat: 32.7767, lng: -96.797 },
    destination: { label: "Atlanta, Georgia, United States", lat: 33.749, lng: -84.388 },
  },
  {
    label: "Seattle → SLC",
    origin: { label: "Seattle, Washington, United States", lat: 47.6062, lng: -122.3321 },
    destination: { label: "Salt Lake City, Utah, United States", lat: 40.7608, lng: -111.891 },
  },
];

export function TripForm({ isLoading, onSubmit }: TripFormProps) {
  const [origin, setOrigin] = useState<WaypointInput | null>(PRESETS[0]!.origin);
  const [originText, setOriginText] = useState(PRESETS[0]!.origin.label);
  const [destination, setDestination] = useState<WaypointInput | null>(PRESETS[0]!.destination);
  const [destinationText, setDestinationText] = useState(PRESETS[0]!.destination.label);
  const [departureLocal, setDepartureLocal] = useState(() => defaultDatetimeLocalValue());
  const [loadWeightInput, setLoadWeightInput] = useState("42000");
  const [intervalMi, setIntervalMi] = useState<10 | 25 | 50>(25);
  const [errors, setErrors] = useState<TripFormErrors>({});
  const [stageIdx, setStageIdx] = useState(0);

  useEffect(() => {
    if (!isLoading) {
      setStageIdx(0);
      return;
    }
    const timer = window.setInterval(() => {
      setStageIdx((prev) => Math.min(PROGRESS_STAGES.length - 1, prev + 1));
    }, 1100);
    return () => window.clearInterval(timer);
  }, [isLoading]);

  const handleSwap = () => {
    setOrigin(destination);
    setOriginText(destinationText);
    setDestination(origin);
    setDestinationText(originText);
    setErrors({});
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const nextErrors = validateTripForm({
      origin,
      destination,
      departureLocal,
      loadWeightInput,
    });
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0 || !origin || !destination) {
      return;
    }
    onSubmit({
      origin,
      destination,
      departure: toIsoWithLocalOffset(departureLocal),
      load_weight_lb: Number(loadWeightInput),
      interval_mi: intervalMi,
    });
  };

  return (
    <form onSubmit={handleSubmit} noValidate className="space-y-3">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="text-[11px] font-medium text-slate-500">Quick trips:</span>
        {PRESETS.map((preset) => (
          <button
            key={preset.label}
            type="button"
            onClick={() => {
              setOrigin(preset.origin);
              setOriginText(preset.origin.label);
              setDestination(preset.destination);
              setDestinationText(preset.destination.label);
              setErrors({});
            }}
            className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] font-medium text-slate-700 hover:bg-slate-100"
          >
            {preset.label}
          </button>
        ))}
      </div>

      <div className="space-y-2">
        <LocationAutocomplete
          label="Origin"
          placeholder="City, address, or hub"
          value={origin}
          text={originText}
          error={errors.origin}
          onTextChange={(next) => {
            setOriginText(next);
            if (origin && next !== origin.label) setOrigin(null);
          }}
          onSelect={(wp) => {
            setOrigin(wp);
            setOriginText(wp.label);
            setErrors((prev) => ({ ...prev, origin: undefined }));
          }}
        />

        <div className="flex justify-end">
          <button
            type="button"
            onClick={handleSwap}
            aria-label="Swap origin and destination"
            className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-50"
          >
            <ArrowUpDown className="h-3 w-3" aria-hidden="true" /> Swap
          </button>
        </div>

        <LocationAutocomplete
          label="Destination"
          placeholder="City, address, or hub"
          value={destination}
          text={destinationText}
          error={errors.destination}
          onTextChange={(next) => {
            setDestinationText(next);
            if (destination && next !== destination.label) setDestination(null);
          }}
          onSelect={(wp) => {
            setDestination(wp);
            setDestinationText(wp.label);
            setErrors((prev) => ({ ...prev, destination: undefined }));
          }}
        />
      </div>

      <div className="grid grid-cols-2 gap-2.5">
        <div>
          <label htmlFor="departure-input" className="block text-xs font-semibold text-slate-700">
            Departure
          </label>
          <input
            id="departure-input"
            type="datetime-local"
            value={departureLocal}
            onChange={(e) => {
              setDepartureLocal(e.target.value);
              setErrors((prev) => ({ ...prev, departure: undefined }));
            }}
            className={`mt-1 w-full rounded-lg border bg-white px-2.5 py-2 text-xs text-slate-900 focus:outline-none focus:ring-2 ${
              errors.departure
                ? "border-red-400 focus:ring-red-200"
                : "border-slate-300 focus:border-slate-900 focus:ring-slate-900/10"
            }`}
          />
          {errors.departure && <p className="mt-1 text-xs text-red-700">{errors.departure}</p>}
        </div>

        <div>
          <label htmlFor="weight-input" className="block text-xs font-semibold text-slate-700">
            Load Weight (lb)
          </label>
          <input
            id="weight-input"
            type="number"
            min={1}
            max={100000}
            step={500}
            value={loadWeightInput}
            onChange={(e) => {
              setLoadWeightInput(e.target.value);
              setErrors((prev) => ({ ...prev, loadWeightLb: undefined }));
            }}
            className={`mt-1 w-full rounded-lg border bg-white px-2.5 py-2 text-xs text-slate-900 focus:outline-none focus:ring-2 ${
              errors.loadWeightLb
                ? "border-red-400 focus:ring-red-200"
                : "border-slate-300 focus:border-slate-900 focus:ring-slate-900/10"
            }`}
          />
          {errors.loadWeightLb && (
            <p className="mt-1 text-xs text-red-700">{errors.loadWeightLb}</p>
          )}
        </div>
      </div>

      <div>
        <span className="block text-xs font-semibold text-slate-700">Sampling Interval</span>
        <div
          role="radiogroup"
          aria-label="Sampling interval in miles"
          className="mt-1 grid grid-cols-3 gap-1.5 rounded-lg bg-slate-100 p-1"
        >
          {INTERVALS.map((val) => {
            const active = intervalMi === val;
            return (
              <button
                key={val}
                type="button"
                role="radio"
                aria-checked={active}
                onClick={() => setIntervalMi(val)}
                className={`rounded-md py-1.5 text-xs font-semibold transition-colors ${
                  active
                    ? "bg-white text-slate-900 shadow-sm"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                {val} mi
              </button>
            );
          })}
        </div>
      </div>

      <button
        type="submit"
        disabled={isLoading}
        className="flex w-full items-center justify-center gap-2 rounded-xl bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-60"
      >
        {isLoading ? (
          <>
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            <span>{PROGRESS_STAGES[stageIdx]}…</span>
          </>
        ) : (
          <>
            <Navigation className="h-4 w-4" aria-hidden="true" />
            <span>Analyze Routes</span>
          </>
        )}
      </button>
    </form>
  );
}
