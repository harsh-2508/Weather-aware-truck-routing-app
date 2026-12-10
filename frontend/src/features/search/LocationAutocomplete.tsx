import { useEffect, useId, useRef, useState } from "react";
import { MapPin } from "lucide-react";
import { fetchGeocodeSuggestions } from "../../api/client";
import type { GeocodeSuggestion, WaypointInput } from "../../types/api";

interface LocationAutocompleteProps {
  label: string;
  placeholder: string;
  value: WaypointInput | null;
  text: string;
  error?: string;
  onTextChange: (nextText: string) => void;
  onSelect: (waypoint: WaypointInput) => void;
}

export function LocationAutocomplete({
  label,
  placeholder,
  value,
  text,
  error,
  onTextChange,
  onSelect,
}: LocationAutocompleteProps) {
  const inputId = useId();
  const listboxId = useId();
  const [suggestions, setSuggestions] = useState<GeocodeSuggestion[]>([]);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const trimmed = text.trim();
    if (trimmed.length < 2 || (value && value.label === trimmed)) {
      setSuggestions([]);
      setOpen(false);
      return;
    }

    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      setLoading(true);
      try {
        const items = await fetchGeocodeSuggestions(trimmed, controller.signal);
        setSuggestions(items);
        setOpen(items.length > 0);
        setActiveIndex(-1);
      } catch {
        if (!controller.signal.aborted) {
          setSuggestions([]);
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }, 300);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [text, value]);

  useEffect(() => {
    const handleOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, []);

  const choose = (item: GeocodeSuggestion) => {
    onSelect({ label: item.full_name, lat: item.lat, lng: item.lng });
    setSuggestions([]);
    setOpen(false);
  };

  return (
    <div ref={containerRef} className="relative">
      <label htmlFor={inputId} className="block text-xs font-semibold text-slate-700">
        {label}
      </label>
      <div className="relative mt-1">
        <MapPin
          className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-slate-400"
          aria-hidden="true"
        />
        <input
          id={inputId}
          type="text"
          role="combobox"
          aria-autocomplete="list"
          aria-expanded={open}
          aria-controls={listboxId}
          value={text}
          placeholder={placeholder}
          onChange={(e) => onTextChange(e.target.value)}
          onFocus={() => {
            if (suggestions.length > 0) setOpen(true);
          }}
          onKeyDown={(e) => {
            if (!open || suggestions.length === 0) return;
            if (e.key === "ArrowDown") {
              e.preventDefault();
              setActiveIndex((prev) => (prev + 1) % suggestions.length);
            } else if (e.key === "ArrowUp") {
              e.preventDefault();
              setActiveIndex((prev) => (prev <= 0 ? suggestions.length - 1 : prev - 1));
            } else if (e.key === "Enter" && activeIndex >= 0) {
              e.preventDefault();
              const picked = suggestions[activeIndex];
              if (picked) choose(picked);
            } else if (e.key === "Escape") {
              setOpen(false);
            }
          }}
          className={`w-full rounded-lg border bg-white py-2 pl-8 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 ${
            error
              ? "border-red-400 focus:ring-red-200"
              : "border-slate-300 focus:border-slate-900 focus:ring-slate-900/10"
          }`}
        />
        {loading && (
          <span className="absolute right-2.5 top-2.5 text-[11px] text-slate-400">...</span>
        )}
      </div>
      {error && <p className="mt-1 text-xs text-red-700">{error}</p>}

      {open && suggestions.length > 0 && (
        <ul
          id={listboxId}
          role="listbox"
          className="absolute z-30 mt-1 max-h-52 w-full overflow-y-auto rounded-lg border border-slate-200 bg-white py-1 shadow-lg"
        >
          {suggestions.map((item, idx) => (
            <li
              key={item.id}
              role="option"
              aria-selected={idx === activeIndex}
              onMouseDown={(e) => {
                e.preventDefault();
                choose(item);
              }}
              className={`cursor-pointer px-3 py-2 text-xs ${
                idx === activeIndex
                  ? "bg-slate-100 text-slate-900"
                  : "text-slate-700 hover:bg-slate-50"
              }`}
            >
              <span className="block font-semibold text-slate-900">{item.name}</span>
              <span className="block truncate text-[11px] text-slate-500">{item.full_name}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
