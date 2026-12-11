# Architecture Overview

## System Diagram

```mermaid
flowchart LR
    UI["React 18 + Vite + Mapbox GL JS"] -->|"GET /api/geocode?q="| API["Django 5 + DRF API"]
    UI -->|"POST /api/analyze"| API
    UI -->|"GET /api/analyses/{id}/heatmap (lazy)"| API

    API --> SVC["Orchestration Services (analyzer.py)"]
    SVC --> DOM["Pure Domain Core (risk, geo, checkpoint, summary, recommendation, heatmap_grid)"]
    SVC --> PROV["Provider Adapters (Protocols)"]
    SVC --> DB[("SQLite / Postgres: AnalysisRecord 24h TTL")]

    PROV --> MB["Mapbox Geocoding v6 + Directions v5"]
    PROV --> OM["Open-Meteo Forecast API"]
    PROV --> CACHE[("Django Cache: LocMem / Redis 30-min TTL")]
```

## Layering Principles

1. **Pure Domain Core (`backend/apps/routing/domain/`)**
   - Zero Django, DRF, or HTTP imports (enforced by AST unit test in `tests/domain/test_heatmap_grid.py`).
   - Built with typed dataclasses (`models.py`) covering risk thresholds, Visvalingam-Whyatt polyline simplification, spatial-grid route deduplication, cumulative-annotation checkpoint interpolation, midpoint mile attribution, lexicographic recommendation, and 25-mile corridor grid generation.

2. **Provider Adapters (`backend/apps/routing/providers/`)**
   - Protocols in `base.py` (`GeocodingProvider`, `RoutingProvider`, `WeatherProvider`) decouple external APIs from domain logic and orchestration.
   - `http_client.py` enforces 8s timeouts, 2 retries with exponential backoff, and `429 Retry-After` handling.
   - `open_meteo.py` deduplicates rounded coordinates `(round(lat, 2), round(lon, 2))`, caches `(lat, lon, forecast_hour)` for 30 minutes, and runs multi-coordinate batches concurrently.

3. **API & Persistence (`backend/apps/routing/api/` & `models.py`)**
   - Consistent JSON errors `{error: {code, message, details}}` via `custom_exception_handler`.
   - `AnalysisRecord` persists analyzed routes and simplified corridor geometries for 24 hours so the frontend can lazily request `/api/analyses/{id}/heatmap` after routes render.
   - `GZipMiddleware` compresses heatmap payloads and `RequestIdMiddleware` attaches `X-Request-ID` to logs and responses.

4. **Frontend Performance (`frontend/src/`)**
   - `RouteMap` is code-split via `React.lazy` and bundled into a separate `mapbox` chunk.
   - TanStack Query caches `/api/analyses/{id}/heatmap` lazily after routes render.
   - `TimeSlider` updates the Mapbox `weather-heatmap` layer's `heatmap-weight` paint property (`h0..h48`) imperatively via `requestAnimationFrame` and direct DOM refs, avoiding React re-renders and zeroing network traffic while scrubbing.
