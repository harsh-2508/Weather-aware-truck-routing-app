# API Reference

All errors follow the JSON envelope:
```json
{
  "error": {
    "code": "validation_error",
    "message": "Human-readable explanation.",
    "details": {}
  }
}
```
HTTP codes: `400` / `422` validation errors, `404` missing/expired analysis, `429` throttled, `502` upstream provider failure, `504` upstream timeout. Stack traces are never exposed.

---

## `GET /healthz`
Verifies database connectivity and returns `200 {"status": "ok"}`.

## `GET /api/geocode?q=<query>`
Proxy for location autocomplete (`q` length `2..256`).
- **Response `200`**:
```json
{
  "suggestions": [
    {
      "id": "dXJu...",
      "name": "Chicago",
      "full_name": "Chicago, Illinois, United States",
      "lat": 41.8781,
      "lng": -87.6298
    }
  ]
}
```

## `POST /api/analyze`
Throttled (`ANALYZE_THROTTLE_RATE`, default `30/minute`). Persists analysis for 24 hours.
- **Request**:
```json
{
  "origin": { "label": "Chicago, Illinois, United States", "lat": 41.8781, "lng": -87.6298 },
  "destination": { "label": "Denver, Colorado, United States", "lat": 39.7392, "lng": -104.9903 },
  "departure": "2026-12-10T17:00:00-06:00",
  "load_weight_lb": 42000,
  "interval_mi": 25
}
```
- **Validation**:
  - `departure`: ISO 8601 with UTC offset; `>= now - 1h` and `<= now + FORECAST_HORIZON_DAYS`.
  - `load_weight_lb`: integer `1..100000`.
  - `interval_mi`: `10 | 25 | 50`.
  - Origin and destination must be `>= 1` mile apart.
- **Response `200`**:
  Returns `analysis_id`, `scenario_active`, `weather_scenario`, `routes[]` (each with `id`, `label`, `via`, `distance_mi`, `duration_s`, `depart_local`, `arrive_local`, simplified `geometry`, GeoJSON `risk_segments`, `summary`, and `checkpoints[]`), `recommendation` (`recommended_route_id`, `status`, `reason`, `message`, `ranking[]`), and `warnings[]`.

## `GET /api/analyses/{analysis_id}/heatmap`
Lazily generates and caches the `0–48h` corridor grid (`<= 400` points, `~25 mi` buffer, `~15 mi` auto-scaled spacing), scored using the analysis's `load_weight_lb`. Gzipped by Django middleware.
- **Response `200`**:
```json
{
  "analysis_id": "uuid",
  "base_time": "2026-12-10T23:00:00+00:00",
  "hours": 49,
  "point_count": 310,
  "scenario_active": false,
  "weather_scenario": null,
  "points": [
    {
      "lat": 41.2,
      "lng": -96.5,
      "levels": [0, 1, 2, "...49 items"],
      "wind": [18.4, "..."],
      "rain": [0.0, "..."],
      "snow": [0.0, "..."]
    }
  ]
}
```
