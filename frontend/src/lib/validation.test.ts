import { describe, expect, it } from "vitest";
import { defaultDatetimeLocalValue } from "./format";
import { validateTripForm } from "./validation";

describe("validateTripForm", () => {
  const origin = { label: "Chicago, IL", lat: 41.88, lng: -87.63 };
  const dest = { label: "Denver, CO", lat: 39.74, lng: -104.99 };
  const now = new Date("2026-12-10T12:00:00Z");

  it("passes valid inputs including load weight boundaries 1 and 100000", () => {
    const dep = defaultDatetimeLocalValue(now);
    expect(
      validateTripForm({
        origin,
        destination: dest,
        departureLocal: dep,
        loadWeightInput: "1",
        now,
      }),
    ).toEqual({});
    expect(
      validateTripForm({
        origin,
        destination: dest,
        departureLocal: dep,
        loadWeightInput: "100000",
        now,
      }),
    ).toEqual({});
  });

  it("rejects out-of-range weight, past departure, and missing waypoints", () => {
    const past = defaultDatetimeLocalValue(new Date(now.getTime() - 3 * 3600 * 1000));
    const errs = validateTripForm({
      origin: null,
      destination: dest,
      departureLocal: past,
      loadWeightInput: "100001",
      now,
    });
    expect(errs.origin).toBeDefined();
    expect(errs.departure).toBeDefined();
    expect(errs.loadWeightLb).toBeDefined();
  });
});
