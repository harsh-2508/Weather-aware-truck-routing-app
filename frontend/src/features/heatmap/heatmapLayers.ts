import type { FeatureCollection, Point } from "geojson";
import type { HeatmapPoint, HeatmapResponse } from "../../types/api";

export type HeatmapMetric = "overall" | "wind" | "rain" | "snow";
export type HeatmapStrategy = "paint-property" | "set-data";

export function normalizePointMetric(
  pt: HeatmapPoint,
  hour: number,
  metric: HeatmapMetric,
): number {
  if (metric === "wind") {
    const w = pt.wind[hour] ?? 0;
    return Math.min(1, Math.max(0.05, w / 55));
  }
  if (metric === "rain") {
    const r = pt.rain[hour] ?? 0;
    return r <= 0.01 ? 0.05 : Math.min(1, Math.max(0.15, r / 1.0));
  }
  if (metric === "snow") {
    const s = pt.snow[hour] ?? 0;
    return s <= 0.01 ? 0.05 : Math.min(1, Math.max(0.15, s / 3.0));
  }
  const lvl = pt.levels[hour] ?? 0;
  // Map levels 0..4 into clean visual weight stops [0.15, 0.35, 0.58, 0.80, 1.0]
  const weights = [0.15, 0.35, 0.58, 0.8, 1.0] as const;
  return weights[lvl] ?? 0.15;
}

/**
 * Strategy A: Single static GeoJSON FeatureCollection with flattened properties h0..h48.
 * Scrubbing only updates `heatmap-weight` via `map.setPaintProperty`.
 */
export function buildStaticHeatmapFeatureCollection(
  heatmap: HeatmapResponse,
  metric: HeatmapMetric,
): FeatureCollection<Point> {
  return {
    type: "FeatureCollection",
    features: heatmap.points.map((pt) => {
      const props: Record<string, number> = {};
      for (let h = 0; h < heatmap.hours; h += 1) {
        props[`h${h}`] = normalizePointMetric(pt, h, metric);
      }
      return {
        type: "Feature",
        geometry: {
          type: "Point",
          coordinates: [pt.lng, pt.lat],
        },
        properties: props,
      };
    }),
  };
}

/**
 * Strategy B: 49 prebuilt FeatureCollections swapped via `source.setData`.
 */
export function buildHourlyFeatureCollections(
  heatmap: HeatmapResponse,
  metric: HeatmapMetric,
): FeatureCollection<Point>[] {
  const collections: FeatureCollection<Point>[] = [];
  for (let h = 0; h < heatmap.hours; h += 1) {
    collections.push({
      type: "FeatureCollection",
      features: heatmap.points.map((pt) => ({
        type: "Feature",
        geometry: {
          type: "Point",
          coordinates: [pt.lng, pt.lat],
        },
        properties: {
          weight: normalizePointMetric(pt, h, metric),
        },
      })),
    });
  }
  return collections;
}
