# Assumptions & Limitations

1. **Car-Based Durations (No Live Traffic / No Truck Speed Profiles):**
   Mapbox Directions (`mapbox/driving`) provides passenger-car driving durations and does not account for commercial truck speed limiters, weigh stations, grade slowdowns, or live traffic congestion.

2. **No Hours-of-Service (HOS) or Rest Breaks:**
   Checkpoint ETAs use cumulative driving duration from departure (`§3.3`). Mandatory FMCSA 11-hour driving / 14-hour on-duty / 30-minute break rules are out of scope (`§11`), so multi-day trips arrive earlier in the model than in real-world operation.

3. **Hourly Forecast Resolution & Nearest-Hour Sampling:**
   Open-Meteo returns hourly forecast steps. Each checkpoint matches the nearest UTC forecast hour (`±30 min`) rather than interpolating weather variables between hours. Localized micro-events (e.g., brief squalls) shorter than 1 hour may be smoothed.

4. **Open-Meteo `start_hour` / `end_hour` Timezone Behavior (Verified in Spike):**
   During our live Open-Meteo spike, combining `start_hour`/`end_hour` with `timezone=auto` evaluated the hour window in each coordinate's **local** timezone, causing time offsets across US timezone boundaries. Therefore:
   - Checkpoint queries use `timezone=auto` + `forecast_days` and convert each coordinate's `hourly.time` to UTC via `utc_offset_seconds` (preserving each checkpoint's IANA timezone for local ETA display).
   - Heatmap grid queries (`0–48h` UTC window) use `timezone=UTC` with `start_hour`/`end_hour` so all up to 400 grid points share the exact same 49 UTC timestamps (`h0..h48`).

5. **Forecast Horizon Extrapolation:**
   If a checkpoint's ETA falls past the latest available Open-Meteo forecast hour, the last available hour is reused, `extrapolated: true` is set on the checkpoint, and a warning banner is surfaced in the response.

6. **Demo Fallback & Simulated Weather Modes:**
   - When `DJANGO_DEBUG=True` and `MAPBOX_SECRET_TOKEN` is unset, `DemoGeocodingProvider` and `DemoRoutingProvider` generate sample corridors with an explicit warning so local evaluation works before adding Mapbox keys. In production (`DJANGO_DEBUG=False`), missing `MAPBOX_SECRET_TOKEN` fails with `502 configuration_error`.
   - `WEATHER_SCENARIO` is disabled by default and intended strictly for deterministic demos/testing (`Simulated weather` badge shown in UI).

7. **Live Provider Spike Verification:**
   Both Open-Meteo and Mapbox (Geocoding v6 + Directions v5) were verified against live API calls:
   - Open-Meteo parameters (`wind_speed_10m`, `wind_gusts_10m`, `rain`, `showers`, `snowfall`), units (`mp/h`, `inch`), `utc_offset_seconds`, and `timezone=UTC` alignment confirmed.
   - Mapbox Geocoding v6 (`Chicago`) and Mapbox Directions v5 (`Chicago -> Denver`: 3 distinct routes with `exclude=toll` fallback, 1-to-1 `annotation.distance`/`duration` vertex alignment, 4.02s full analysis; `Dallas -> Atlanta`: 2 distinct routes, 4.85s; `Seattle -> Salt Lake City`: 2 distinct routes, 4.68s) confirmed.

8. **Shared-IP Open-Meteo 429 Fallback:**
   On shared hosting IPs (e.g., Render free tier) where Open-Meteo's shared `10,000/day` IP quota may be exhausted, `FallbackWeatherProvider` automatically falls back to MET Norway Locationforecast 2.0 (`api.met.no`, no key required, snapped to a `0.75°` grid and cached 30 min) and emits a clear warning banner in `warnings[]`. Gusts are estimated at `1.35×` sustained wind when not supplied by MET Norway, and precipitation is classified as snow (`10:1` ratio) when the MET Norway `symbol_code` indicates snow/sleet or `air_temperature <= 0 °C`.
