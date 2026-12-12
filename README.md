# RouteWeather — Weather-Aware Truck Routing

A full-stack application (Django 5 + DRF backend, React 18 + TypeScript + Mapbox GL JS frontend) that evaluates up to 3 alternative truck routes against forecast weather **at the truck's predicted ETA** along each checkpoint, incorporates **load-weight wind escalation rules**, and renders an interactive **0–48h corridor weather heatmap**.

![RouteWeather analyzed routes and corridor heatmap](docs/screenshots/analyzed_routes.png)

---

## Architecture

```mermaid
flowchart LR
    UI["React 18 + Vite + Mapbox GL JS"] -->|"GET /api/geocode?q="| API["Django 5 + DRF API"]
    UI -->|"POST /api/analyze"| API
    UI -->|"GET /api/analyses/{id}/heatmap"| API
    API --> SVC["Orchestration Services"]
    SVC --> DOM["Pure Domain Core (risk, geo, checkpoint, summary, recommendation, heatmap_grid)"]
    SVC --> PROV["Providers (Mapbox, Open-Meteo, Scenario)"]
    SVC --> DB[("SQLite / Postgres (24h TTL)")]
    PROV --> CACHE[("LocMem / Redis (30-min TTL)")]
```

Deep-dive docs: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · [docs/RISK_LOGIC.md](docs/RISK_LOGIC.md) · [docs/API.md](docs/API.md) · [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md) · [docs/WALKTHROUGH_OUTLINE.md](docs/WALKTHROUGH_OUTLINE.md)

---

## Local Setup

### Option A — Docker Compose
```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
# Add MAPBOX_SECRET_TOKEN in backend/.env and VITE_MAPBOX_PUBLIC_TOKEN in frontend/.env
docker compose up --build
```

### Option B — Local Python & Node (6 commands)
```bash
cp backend/.env.example backend/.env && cp frontend/.env.example frontend/.env
python3 -m venv backend/.venv && backend/.venv/bin/pip install -e "backend/.[dev]"
backend/.venv/bin/python backend/manage.py migrate
backend/.venv/bin/python backend/manage.py runserver 127.0.0.1:8000 &
cd frontend && npm install && npm run dev -- --host 127.0.0.1 --port 5173
```
Open `http://127.0.0.1:5173`. *(When `DJANGO_DEBUG=True` and `MAPBOX_SECRET_TOKEN` is blank, a local demo corridor fallback runs automatically alongside live Open-Meteo weather so you can test immediately.)*

---

## Environment Variables

### Backend (`backend/.env`)
| Variable | Required | Default | Description |
|---|---|---|---|
| `DJANGO_SECRET_KEY` | Prod | `dev-only-insecure-secret-key` | Django cryptographic signing key |
| `DJANGO_DEBUG` | No | `False` | Enable debug mode & local demo routing fallback |
| `DJANGO_ALLOWED_HOSTS` | Yes | `localhost,127.0.0.1` | Comma-separated allowed hostnames |
| `DATABASE_URL` | Prod | SQLite (`db.sqlite3`) | Postgres connection URI in production |
| `REDIS_URL` | No | `LocMemCache` | Optional Redis URL for shared weather cache |
| `CORS_ALLOWED_ORIGINS` | Yes | `http://localhost:5173` | Frontend origin(s) allowed by CORS |
| `MAPBOX_SECRET_TOKEN` | Yes (Prod) | `""` | Server-side Mapbox token for Geocoding v6 & Directions v5 |
| `WEATHER_SCENARIO` | No | `""` | Optional demo injector (`storm_corridor`, `blizzard_pass`, `crosswind_warning`) |
| `FORECAST_HORIZON_DAYS` | No | `7` | Maximum days ahead allowed for departure validation |

### Frontend (`frontend/.env`)
| Variable | Required | Default | Description |
|---|---|---|---|
| `VITE_API_BASE_URL` | Yes | `http://localhost:8000` | Base URL of the Django backend |
| `VITE_MAPBOX_PUBLIC_TOKEN` | Recommended | `""` | URL-restricted Mapbox public token (falls back to CARTO raster tiles locally if unset) |

---

## API Summary
- `GET /healthz` — DB connectivity check.
- `GET /api/geocode?q=` — Autocomplete suggestions proxy.
- `POST /api/analyze` — Validates inputs, fetches up to 3 distinct routes (with `exclude=toll`/`exclude=ferry` diversity fallback & 200 m dedupe), samples checkpoints every 10/25/50 mi using per-segment cumulative annotations, scores Open-Meteo weather at each checkpoint's ETA, ranks routes, and persists for 24h.
- `GET /api/analyses/{id}/heatmap` — Lazily builds a `<= 400`-point corridor grid (25-mi buffer, ~15-mi spacing) across hours `0..48` UTC, scored with the trip's load weight (gzipped).

---

## Risk & Recommendation Logic (Worked Example)

Thresholds (`LOW=0 .. NO_TRAVEL=4`):
- **Wind (mph):** `<25` Low · `25–<35` Moderate · `35–<45` High · `45–<55` Severe · `≥55` No Travel
- **Rain (in/hr):** `<0.10` Low · `0.10–<0.25` Moderate · `0.25–<0.50` High · `0.50–1.00` Severe · `>1.00` No Travel
- **Snow (in/hr):** `<0.50` Low · `0.50–<1.00` Moderate · `1.00–<2.00` High · `2.00–3.00` Severe · `>3.00` No Travel

Load escalation (strict `>` thresholds; raises risk only):
- `35 <= wind < 45` & `load > 40,000 lb` → at least **Severe**
- `45 <= wind < 55` & `load > 30,000 lb` → **No Travel**

**Worked Example:** With a **42,000 lb** load, if Route A (14h 10m) crosses 38 miles of `41 mph` wind (escalated High → Severe) while Route B (14h 52m) stays below `30 mph` wind (Moderate), Route B wins on tier 2 (`severe_miles`: `0` vs `38`) and explains:
> *"Route B avoids 38 mi of Severe weather that Route A (fastest) crosses, for +42 min."*

---

## Assumptions & Limitations
- Passenger-car driving durations from Mapbox Directions (no truck-specific bridge/hazmat restrictions or live traffic).
- Driving time only (no Hours-of-Service rest stops modeled).
- Hourly Open-Meteo resolution matched to nearest forecast hour (`extrapolated: true` beyond horizon).

---

## Testing
```bash
# Backend
cd backend && .venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/pytest

# Frontend
cd frontend && npm run lint && npm run typecheck && npm test && npm run build
```

---

## Deployment Instructions

### 1. Backend on Render (using `render.yaml` + `backend/Dockerfile`)
1. Push this repository to GitHub.
2. In the Render dashboard, click **New → Blueprint** and select the repo (`render.yaml` provisions the Docker web service on the free tier, free Postgres DB, `WEB_CONCURRENCY=2`, `*.vercel.app` CORS regex, automatic `RENDER_EXTERNAL_HOSTNAME` in `ALLOWED_HOSTS`, and `/healthz` check).
3. When prompted, enter `MAPBOX_SECRET_TOKEN` (your Mapbox server token). *(If you attach a custom frontend domain later, add it to `CORS_ALLOWED_ORIGINS`.)*
4. `backend/Dockerfile` automatically runs `python manage.py migrate --noinput` on startup and binds `gunicorn` to Render's `$PORT`.
5. Verify `https://<your-render-service>.onrender.com/healthz` returns `{"status": "ok"}`.

### 2. Frontend on Vercel (using `frontend/vercel.json`)
1. Import the GitHub repository in Vercel and set **Root Directory** to `frontend`.
2. Add Environment Variables:
   - `VITE_API_BASE_URL` = `https://<your-render-service>.onrender.com`
   - `VITE_MAPBOX_PUBLIC_TOKEN` = your URL-restricted Mapbox `pk.` token (restrict to your `*.vercel.app` domain in Mapbox).
3. Click **Deploy** — `frontend/vercel.json` builds with `npm run build` (`dist/`) and rewrites SPA routes to `/index.html`.
