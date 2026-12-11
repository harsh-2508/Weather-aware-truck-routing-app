# Risk Classification & Recommendation Logic

## 1. Condition Thresholds (Single Source of Truth: `domain/risk.py`)

Risk levels: `LOW=0`, `MODERATE=1`, `HIGH=2`, `SEVERE=3`, `NO_TRAVEL=4`.

| Condition | Low (0) | Moderate (1) | High (2) | Severe (3) | No Travel (4) |
|---|---|---|---|---|---|
| Wind (`wind_speed_10m`, mph) | `< 25` | `25 – <35` | `35 – <45` | `45 – <55` | `>= 55` |
| Rain (`rain + showers`, in/hr) | `< 0.10` | `0.10 – <0.25` | `0.25 – <0.50` | `0.50 – 1.00` | `> 1.00` |
| Snow (`snowfall`, in/hr) | `< 0.50` | `0.50 – <1.00` | `1.00 – <2.00` | `2.00 – 3.00` | `> 3.00` |

**Boundary rules:**
- Lower bounds are inclusive (`>=`) so values exactly on a boundary take the higher category.
- Exceptions: Rain `> 1.00` and Snow `> 3.00` are strict (`>`), so `1.00 in/hr` rain and `3.00 in/hr` snow are `SEVERE`.

## 2. Load-Weight Escalation Rules

Starting from `base_level = max(wind_level, rain_level, snow_level)`, load rules can **only raise** the final risk level:
- `wind >= 55 mph` → `NO_TRAVEL` for any load.
- `45 <= wind < 55 mph` **and** `load_weight_lb > 30,000` → `NO_TRAVEL`.
- `35 <= wind < 45 mph` **and** `load_weight_lb > 40,000` → at least `SEVERE`.
- Load thresholds are strict (`>`), so exactly `30,000 lb` or `40,000 lb` does not escalate.

## 3. Mile Attribution & Summary

- Checkpoint `0` owns `[0, midpoint(0, 1)]`.
- Interior checkpoint `i` owns `[midpoint(i-1, i), midpoint(i, i+1)]`.
- Final checkpoint `N-1` (destination) owns `[midpoint(N-2, N-1), total_distance_mi]`.
- Owned miles telescope cleanly and sum exactly to `total_distance_mi`.
- `avg_risk = sum(owned_miles_i * level_i) / total_distance_mi` (0.00–4.00).

## 4. Route Recommendation (Lexicographic Sort)

Routes are ranked ascending by:
1. `no_travel_miles`
2. `severe_miles`
3. `high_miles`
4. `round(avg_risk, 2)`
5. `duration_s`

If all routes have `no_travel_miles > 0`, the least-bad route is returned with `status = "no_safe_route"` and a prompt suggesting a later departure.

### Worked Example

Suppose a truck carries **42,000 lb** across two routes:
- **Route A (Fastest — 14h 10m):** Crosses a 38-mile stretch with `41 mph` winds. Because `35 <= 41 < 45` and `42,000 > 40,000`, those 38 miles escalate from High to **Severe** (`severe_miles = 38.0`).
- **Route B (14h 52m):** Takes a southern detour where wind peaks at `30 mph` (`Moderate`, `severe_miles = 0.0`, `high_miles = 0.0`).
- Comparing `(0, 38.0, ...)` vs `(0, 0.0, ...)`, **Route B** wins on Tier 2 (`severe_miles`), producing:
  `"Route B avoids 38 mi of Severe weather that Route A (fastest) crosses, for +42 min."`
