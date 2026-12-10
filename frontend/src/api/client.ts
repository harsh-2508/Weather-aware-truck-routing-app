import type {
  AnalyzeRequest,
  AnalyzeResponse,
  ApiErrorEnvelope,
  GeocodeSuggestion,
  HeatmapResponse,
} from "../types/api";

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000").replace(/\/$/, "");

export class ApiClientError extends Error {
  readonly code: string;
  readonly status: number;
  readonly details?: unknown;

  constructor(code: string, message: string, status: number, details?: unknown) {
    super(message);
    this.code = code;
    this.status = status;
    this.details = details;
  }
}

async function parseJsonOrThrow<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let payload: ApiErrorEnvelope | null = null;
    try {
      payload = (await response.json()) as ApiErrorEnvelope;
    } catch {
      payload = null;
    }
    if (payload?.error) {
      throw new ApiClientError(
        payload.error.code,
        payload.error.message,
        response.status,
        payload.error.details,
      );
    }
    throw new ApiClientError(
      "http_error",
      `Request failed with status ${response.status}.`,
      response.status,
    );
  }
  return (await response.json()) as T;
}

export async function fetchGeocodeSuggestions(
  query: string,
  signal?: AbortSignal,
): Promise<GeocodeSuggestion[]> {
  const url = `${API_BASE}/api/geocode?q=${encodeURIComponent(query)}`;
  const res = await fetch(url, { signal });
  const data = await parseJsonOrThrow<{ suggestions: GeocodeSuggestion[] }>(res);
  return data.suggestions;
}

export async function postAnalyzeTrip(body: AnalyzeRequest): Promise<AnalyzeResponse> {
  const res = await fetch(`${API_BASE}/api/analyze`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return parseJsonOrThrow<AnalyzeResponse>(res);
}

export async function fetchAnalysisHeatmap(analysisId: string): Promise<HeatmapResponse> {
  const res = await fetch(`${API_BASE}/api/analyses/${encodeURIComponent(analysisId)}/heatmap`);
  return parseJsonOrThrow<HeatmapResponse>(res);
}
