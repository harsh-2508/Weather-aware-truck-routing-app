export type RiskLevelValue = 0 | 1 | 2 | 3 | 4;

export interface WaypointInput {
  label: string;
  lat: number;
  lng: number;
}

export interface GeocodeSuggestion {
  id: string;
  name: string;
  full_name: string;
  lat: number;
  lng: number;
}

export interface AnalyzeRequest {
  origin: WaypointInput;
  destination: WaypointInput;
  departure: string; // ISO 8601 with offset
  load_weight_lb: number;
  interval_mi: 10 | 25 | 50;
}

export interface CheckpointWeather {
  wind_mph: number;
  gust_mph: number;
  rain_in_hr: number;
  snow_in_hr: number;
  forecast_hour: string;
  extrapolated: boolean;
}

export interface CheckpointRisk {
  level: RiskLevelValue;
  level_name: string;
  wind_level: RiskLevelValue;
  rain_level: RiskLevelValue;
  snow_level: RiskLevelValue;
  load_adjusted: boolean;
  driving_condition: string;
  reasons: string[];
}

export interface Checkpoint {
  index: number;
  mile: number;
  lat: number;
  lng: number;
  eta_utc: string;
  eta_local: string;
  tz: string;
  weather: CheckpointWeather;
  risk: CheckpointRisk;
}

export interface RiskSegmentFeature {
  type: "Feature";
  properties: {
    level: RiskLevelValue;
    level_name: string;
  };
  geometry: {
    type: "LineString";
    coordinates: [number, number][];
  };
}

export interface RouteSummary {
  miles_by_level: Record<"low" | "moderate" | "high" | "severe" | "no_travel", number>;
  avg_risk: number;
  max_risk: RiskLevelValue;
  max_risk_name: string;
  checkpoint_counts: Record<"low" | "moderate" | "high" | "severe" | "no_travel", number>;
  worst_checkpoint_index: number;
  worst_checkpoint_mile: number;
  worst_condition: string;
  has_no_travel: boolean;
  distance_mi: number;
  duration_s: number;
  depart_local: string;
  arrive_local: string;
}

export interface AnalyzedRoute {
  id: string;
  label: string;
  via: string;
  distance_mi: number;
  duration_s: number;
  depart_utc: string;
  arrive_utc: string;
  depart_local: string;
  arrive_local: string;
  geometry: {
    type: "LineString";
    coordinates: [number, number][];
  };
  risk_segments: {
    type: "FeatureCollection";
    features: RiskSegmentFeature[];
  };
  summary: RouteSummary;
  checkpoints: Checkpoint[];
}

export interface RankingEntry {
  route_id: string;
  label: string;
  rank: number;
  no_travel_miles: number;
  severe_miles: number;
  high_miles: number;
  avg_risk_rounded: number;
  duration_s: number;
  separating_criterion: string | null;
}

export interface Recommendation {
  recommended_route_id: string;
  recommended_label: string;
  status: "recommended" | "no_safe_route";
  reason: string;
  message: string | null;
  ranking: RankingEntry[];
}

export interface AnalyzeResponse {
  analysis_id: string;
  origin: WaypointInput;
  destination: WaypointInput;
  departure_utc: string;
  load_weight_lb: number;
  interval_mi: 10 | 25 | 50;
  scenario_active: boolean;
  weather_scenario: string | null;
  routes: AnalyzedRoute[];
  recommendation: Recommendation;
  warnings: string[];
}

export interface HeatmapPoint {
  lat: number;
  lng: number;
  levels: RiskLevelValue[];
  wind: number[];
  rain: number[];
  snow: number[];
}

export interface HeatmapResponse {
  analysis_id: string;
  base_time: string;
  hours: number;
  point_count: number;
  scenario_active: boolean;
  weather_scenario: string | null;
  points: HeatmapPoint[];
}

export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    details?: unknown;
  };
}
