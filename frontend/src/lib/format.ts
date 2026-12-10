export function formatDurationSeconds(totalSeconds: number): string {
  const rounded = Math.max(0, Math.round(totalSeconds));
  const hours = Math.floor(rounded / 3600);
  const minutes = Math.round((rounded % 3600) / 60);
  if (minutes === 60) {
    return `${hours + 1}h 0m`;
  }
  if (hours === 0) {
    return `${minutes}m`;
  }
  return `${hours}h ${minutes}m`;
}

export function formatLocalTimestamp(isoWithOffset: string, tzName?: string): string {
  const match = isoWithOffset.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/);
  if (!match) {
    return isoWithOffset;
  }
  const [, year, month, day, hourStr, minStr] = match;
  const dateObj = new Date(Date.UTC(Number(year), Number(month) - 1, Number(day)));
  const monthDay = dateObj.toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });
  const hour24 = Number(hourStr);
  const suffix = hour24 >= 12 ? "PM" : "AM";
  const hour12 = hour24 % 12 || 12;
  const tzShort = tzName ? tzName.split("/").pop()?.replace(/_/g, " ") : "";
  return tzShort
    ? `${monthDay}, ${hour12}:${minStr} ${suffix} (${tzShort})`
    : `${monthDay}, ${hour12}:${minStr} ${suffix}`;
}

export function defaultDatetimeLocalValue(now: Date = new Date()): string {
  const target = new Date(now.getTime() + 60 * 60 * 1000);
  target.setMinutes(0, 0, 0);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${target.getFullYear()}-${pad(target.getMonth() + 1)}-${pad(target.getDate())}T${pad(target.getHours())}:${pad(target.getMinutes())}`;
}

export function toIsoWithLocalOffset(datetimeLocalValue: string): string {
  const date = new Date(datetimeLocalValue);
  if (Number.isNaN(date.getTime())) {
    return "";
  }
  const offsetMin = -date.getTimezoneOffset();
  const sign = offsetMin >= 0 ? "+" : "-";
  const absMin = Math.abs(offsetMin);
  const oh = String(Math.floor(absMin / 60)).padStart(2, "0");
  const om = String(absMin % 60).padStart(2, "0");
  const pad = (n: number) => String(n).padStart(2, "0");
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}:00${sign}${oh}:${om}`
  );
}

export function formatSliderHourLabel(baseTimeUtcIso: string, offsetHours: number): string {
  const baseMs = Date.parse(baseTimeUtcIso);
  if (Number.isNaN(baseMs)) {
    return `+${offsetHours}h`;
  }
  const dt = new Date(baseMs + offsetHours * 3600 * 1000);
  const formatted = dt.toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
  return `${formatted} (+${offsetHours}h)`;
}
