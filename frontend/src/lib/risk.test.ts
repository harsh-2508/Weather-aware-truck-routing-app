import { describe, expect, it } from "vitest";
import { buildRiskBarSegments } from "./risk";
import type { RouteSummary } from "../types/api";

describe("buildRiskBarSegments", () => {
  it("computes percentage widths summing to 100% and filters zero levels", () => {
    const summary: RouteSummary = {
      miles_by_level: { low: 50, moderate: 25, high: 25, severe: 0, no_travel: 0 },
      avg_risk: 0.75,
      max_risk: 2,
      max_risk_name: "High",
      checkpoint_counts: { low: 2, moderate: 1, high: 1, severe: 0, no_travel: 0 },
      worst_checkpoint_index: 3,
      worst_checkpoint_mile: 75,
      worst_condition: "Wind",
      has_no_travel: false,
      distance_mi: 100,
      duration_s: 5400,
      depart_local: "2026-12-10T10:00:00-06:00",
      arrive_local: "2026-12-10T11:30:00-06:00",
    };

    const segments = buildRiskBarSegments(summary);
    expect(segments.map((s) => s.key)).toEqual(["low", "moderate", "high"]);
    expect(segments.map((s) => s.percent)).toEqual([50, 25, 25]);
  });
});
