# Walkthrough Script Outline (~8 Minutes)

## Timing Breakdown
1. **Problem (0:30)**
   - Why standard fastest-route navigation fails heavy commercial trucks: weather at departure != weather when the truck arrives at mile 600, and high-profile loads tip at lower wind speeds than passenger cars.
2. **Live Demo — Happy Path (2:00)**
   - Open `RouteWeather`, pick **Chicago → Denver**, set load weight to **42,000 lb**, sampling **25 mi**, click **Analyze Routes**.
   - Point out staged loading progress, the Recommended banner, 3 route cards with local depart/arrive times, stacked risk bars, and badges.
   - Click between routes on the left panel and click a checkpoint row to fly the map and inspect the weather popup.
3. **Risk Rules, Boundaries & Load Escalation (1:30)**
   - Walk through `backend/apps/routing/domain/risk.py`: single-source threshold table, strict `> 1.00` rain / `> 3.0` snow exceptions, and strict `> 30,000 lb` / `> 40,000 lb` wind escalation rules.
   - Demonstrate with `WEATHER_SCENARIO=crosswind_warning` at `40,000 lb` vs `42,000 lb` (or `storm_corridor`) showing `"Simulated weather"` badge and human-readable escalation reason (`"Wind 47 mph (Severe) + 36,000 lb load → No Travel"`).
4. **Recommendation Logic Worked Example (1:00)**
   - Walk through the 5-tier lexicographic key (`no_travel_miles → severe_miles → high_miles → round(avg_risk, 2) → duration`) in `domain/recommendation.py`.
   - Show how Route B beats faster Route A when Route A hits Severe/No Travel miles, and show `status = "no_safe_route"` using `WEATHER_SCENARIO=blizzard_pass`.
5. **Heatmap & 60fps Slider Performance (1:00)**
   - Scrub the `0–48h` corridor heatmap slider while keeping DevTools Network tab open (confirming zero network calls).
   - Explain why the heatmap uses a single static GeoJSON source with `h0..h48` properties + `requestAnimationFrame`-throttled `setPaintProperty('heatmap-weight', ...)` outside React's render tree.
6. **Architecture & Code Quality (1:30)**
   - Highlight pure domain isolation (`domain/` has zero Django/HTTP imports, verified by AST test).
   - Highlight provider Protocols (`GeocodingProvider`, `RoutingProvider`, `WeatherProvider`), concurrent Open-Meteo batching with 30-min cache, and 67 backend + 6 frontend automated tests + CI workflow.
7. **Trade-offs & Next Steps (0:30)**
   - Mention car-based durations, no HOS rest-stop modeling, hourly weather resolution, and future truck-height/bridge restrictions + HOS break scheduling.

## Suggested Demo Trips & Scenario Flag

| Trip | Load Weight | Suggested Scenario (`backend/.env`) | What It Demonstrates |
|---|---|---|---|
| **Chicago, IL → Denver, CO** (~1,000 mi) | `42,000 lb` | `WEATHER_SCENARIO=storm_corridor` | Route A hits Severe/No Travel storm; Route B recommended with clear time trade-off |
| **Chicago, IL → Denver, CO** | `36,000 lb` vs `30,000 lb` | `WEATHER_SCENARIO=crosswind_warning` | Strict `> 30,000 lb` load escalation rule flipping Severe → No Travel |
| **Seattle, WA → Salt Lake City, UT** (~840 mi) | `48,000 lb` | `WEATHER_SCENARIO=blizzard_pass` | `no_safe_route` warning banner recommending later departure |

*(Remember to leave `WEATHER_SCENARIO` unset when demonstrating real-time Open-Meteo weather.)*
