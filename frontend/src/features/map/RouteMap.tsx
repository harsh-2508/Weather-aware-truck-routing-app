import "mapbox-gl/dist/mapbox-gl.css";
import "maplibre-gl/dist/maplibre-gl.css";
import type { FeatureCollection, LineString, Point } from "geojson";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import MapboxMap, {
  Layer as MapboxLayer,
  Marker as MapboxMarker,
  NavigationControl as MapboxNavigationControl,
  Popup as MapboxPopup,
  Source as MapboxSource,
  type MapLayerMouseEvent as MapboxLayerMouseEvent,
  type MapRef as MapboxMapRef,
} from "react-map-gl";
import MaplibreMap, {
  Layer as MaplibreLayer,
  Marker as MaplibreMarker,
  NavigationControl as MaplibreNavigationControl,
  Popup as MaplibrePopup,
  Source as MaplibreSource,
  type MapLayerMouseEvent as MaplibreLayerMouseEvent,
  type MapRef as MaplibreMapRef,
} from "react-map-gl/maplibre";
import { RiskChip } from "../../components/RiskChip";
import { formatLocalTimestamp } from "../../lib/format";
import { RISK_LEVEL_META } from "../../lib/risk";
import type { AnalyzedRoute, Checkpoint, HeatmapResponse, WaypointInput } from "../../types/api";
import {
  buildHourlyFeatureCollections,
  buildStaticHeatmapFeatureCollection,
  type HeatmapMetric,
  type HeatmapStrategy,
} from "../heatmap/heatmapLayers";
import { TimeSlider } from "../heatmap/TimeSlider";

const MAPBOX_PUBLIC_TOKEN = (import.meta.env.VITE_MAPBOX_PUBLIC_TOKEN ?? "").trim();

const EMPTY_FC: FeatureCollection = { type: "FeatureCollection", features: [] };

const FALLBACK_RASTER_STYLE = {
  version: 8 as const,
  sources: {
    "carto-light": {
      type: "raster" as const,
      tiles: [
        "https://a.basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png",
        "https://b.basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png",
        "https://c.basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png",
      ],
      tileSize: 256,
      attribution: "© OpenStreetMap contributors © CARTO",
    },
  },
  layers: [
    {
      id: "carto-light-layer",
      type: "raster" as const,
      source: "carto-light",
      minzoom: 0,
      maxzoom: 19,
    },
  ],
};

interface RouteMapProps {
  origin: WaypointInput | null;
  destination: WaypointInput | null;
  routes: AnalyzedRoute[];
  selectedRouteId: string | null;
  selectedCheckpoint: Checkpoint | null;
  heatmap: HeatmapResponse | undefined;
  heatmapLoading: boolean;
  departureUtcIso: string | null;
  onSelectRoute: (routeId: string) => void;
  onSelectCheckpoint: (checkpoint: Checkpoint | null) => void;
}

interface GenericMapHandle {
  isStyleLoaded: () => boolean;
  getLayer: (id: string) => unknown;
  getSource: (id: string) => unknown;
  setPaintProperty: (layerId: string, name: string, value: unknown) => void;
  fitBounds: (bounds: [[number, number], [number, number]], options?: object) => void;
  flyTo: (options: { center: [number, number]; zoom: number; duration: number }) => void;
}

export default function RouteMap({
  origin,
  destination,
  routes,
  selectedRouteId,
  selectedCheckpoint,
  heatmap,
  heatmapLoading,
  departureUtcIso,
  onSelectRoute,
  onSelectCheckpoint,
}: RouteMapProps) {
  const mapInstanceRef = useRef<GenericMapHandle | null>(null);
  const [mapReady, setMapReady] = useState(false);
  const [heatmapVisible, setHeatmapVisible] = useState(true);
  const [metric, setMetric] = useState<HeatmapMetric>("overall");
  const [strategy] = useState<HeatmapStrategy>("paint-property");
  const currentHourRef = useRef(0);
  const rafPendingRef = useRef(false);

  const useMapbox = Boolean(MAPBOX_PUBLIC_TOKEN);

  const getMapInstance = useCallback((): GenericMapHandle | null => {
    return mapInstanceRef.current;
  }, []);

  const selectedRoute = useMemo(
    () => routes.find((r) => r.id === selectedRouteId) ?? routes[0] ?? null,
    [routes, selectedRouteId],
  );

  const unselectedGeoJson = useMemo<FeatureCollection<LineString>>(
    () => ({
      type: "FeatureCollection",
      features: routes
        .filter((r) => r.id !== selectedRoute?.id)
        .map((r) => ({
          type: "Feature",
          properties: { routeId: r.id, label: r.label },
          geometry: r.geometry,
        })),
    }),
    [routes, selectedRoute?.id],
  );

  const selectedRiskGeoJson = useMemo<FeatureCollection<LineString>>(
    () =>
      selectedRoute
        ? (selectedRoute.risk_segments as unknown as FeatureCollection<LineString>)
        : { type: "FeatureCollection", features: [] },
    [selectedRoute],
  );

  const checkpointsGeoJson = useMemo<FeatureCollection<Point>>(
    () => ({
      type: "FeatureCollection",
      features: (selectedRoute?.checkpoints ?? []).map((cp) => ({
        type: "Feature",
        properties: {
          index: cp.index,
          level: cp.risk.level,
          mile: cp.mile,
        },
        geometry: {
          type: "Point",
          coordinates: [cp.lng, cp.lat],
        },
      })),
    }),
    [selectedRoute],
  );

  const staticHeatmapGeoJson = useMemo(() => {
    if (!heatmap || strategy !== "paint-property") {
      return EMPTY_FC as FeatureCollection<Point>;
    }
    return buildStaticHeatmapFeatureCollection(heatmap, metric);
  }, [heatmap, metric, strategy]);

  const hourlyCollections = useMemo(() => {
    if (!heatmap || strategy !== "set-data") {
      return [];
    }
    return buildHourlyFeatureCollections(heatmap, metric);
  }, [heatmap, metric, strategy]);

  const applyHourToMap = useCallback(
    (hour: number) => {
      currentHourRef.current = hour;
      if (rafPendingRef.current) return;
      rafPendingRef.current = true;
      window.requestAnimationFrame(() => {
        rafPendingRef.current = false;
        const map = getMapInstance();
        if (!map || !map.isStyleLoaded()) return;

        const targetHour = currentHourRef.current;
        if (strategy === "paint-property") {
          if (map.getLayer("weather-heatmap")) {
            map.setPaintProperty("weather-heatmap", "heatmap-weight", [
              "coalesce",
              ["get", `h${targetHour}`],
              0.15,
            ]);
          }
        } else {
          const src = map.getSource("weather-heatmap-source") as
            { setData?: (d: FeatureCollection<Point>) => void } | undefined;
          const fc = hourlyCollections[targetHour];
          if (src?.setData && fc) {
            src.setData(fc);
          }
        }
      });
    },
    [getMapInstance, hourlyCollections, strategy],
  );

  const fitAllRoutes = useCallback(() => {
    const map = getMapInstance();
    if (!map || routes.length === 0) return;
    let minLng = 180;
    let maxLng = -180;
    let minLat = 90;
    let maxLat = -90;
    for (const r of routes) {
      for (const [lng, lat] of r.geometry.coordinates) {
        if (lng < minLng) minLng = lng;
        if (lng > maxLng) maxLng = lng;
        if (lat < minLat) minLat = lat;
        if (lat > maxLat) maxLat = lat;
      }
    }
    if (minLng <= maxLng && minLat <= maxLat) {
      map.fitBounds(
        [
          [minLng, minLat],
          [maxLng, maxLat],
        ],
        { padding: { top: 48, right: 48, bottom: 130, left: 48 }, duration: 600 },
      );
    }
  }, [getMapInstance, routes]);

  useEffect(() => {
    if (mapReady) {
      applyHourToMap(currentHourRef.current);
    }
  }, [mapReady, staticHeatmapGeoJson, applyHourToMap]);

  useEffect(() => {
    if (mapReady) {
      fitAllRoutes();
    }
  }, [mapReady, fitAllRoutes]);

  useEffect(() => {
    const map = getMapInstance();
    if (!map || !selectedCheckpoint) return;
    map.flyTo({
      center: [selectedCheckpoint.lng, selectedCheckpoint.lat],
      zoom: 7.5,
      duration: 550,
    });
  }, [getMapInstance, selectedCheckpoint]);

  const handleMapClick = (e: MapboxLayerMouseEvent | MaplibreLayerMouseEvent) => {
    const feat = e.features?.[0];
    if (!feat) return;
    if (feat.layer?.id === "checkpoints-circle") {
      const idx = Number(feat.properties?.index);
      const cp = selectedRoute?.checkpoints.find((c) => c.index === idx) ?? null;
      onSelectCheckpoint(cp);
    } else if (feat.layer?.id === "routes-unselected") {
      const routeId = String(feat.properties?.routeId ?? "");
      if (routeId) onSelectRoute(routeId);
    }
  };

  // Pick wrapper components cleanly depending on whether a Mapbox public token is configured
  const SourceComp = useMapbox ? MapboxSource : MaplibreSource;
  const LayerComp = useMapbox ? MapboxLayer : MaplibreLayer;
  const MarkerComp = useMapbox ? MapboxMarker : MaplibreMarker;
  const PopupComp = useMapbox ? MapboxPopup : MaplibrePopup;
  const NavControlComp = useMapbox ? MapboxNavigationControl : MaplibreNavigationControl;

  const heatmapSourceData =
    strategy === "paint-property"
      ? staticHeatmapGeoJson
      : (hourlyCollections[0] ?? (EMPTY_FC as FeatureCollection<Point>));

  const mapChildren = (
    <>
      <NavControlComp position="top-right" />

      {/* 1. Heatmap layer always mounted first so it stays beneath routes and markers */}
      <SourceComp id="weather-heatmap-source" type="geojson" data={heatmapSourceData}>
        <LayerComp
          id="weather-heatmap"
          type="heatmap"
          layout={{ visibility: heatmapVisible && Boolean(heatmap) ? "visible" : "none" }}
          paint={{
            "heatmap-weight": ["coalesce", ["get", "h0"], ["get", "weight"], 0.15],
            "heatmap-intensity": ["interpolate", ["linear"], ["zoom"], 3, 0.85, 7, 1.35, 11, 1.8],
            "heatmap-radius": ["interpolate", ["linear"], ["zoom"], 3, 22, 6, 36, 9, 54],
            "heatmap-opacity": 0.65,
            "heatmap-color": [
              "interpolate",
              ["linear"],
              ["heatmap-density"],
              0,
              "rgba(21,128,61,0)",
              0.15,
              "rgba(34,197,94,0.45)",
              0.35,
              "rgba(234,179,8,0.65)",
              0.55,
              "rgba(249,115,22,0.78)",
              0.78,
              "rgba(220,38,38,0.86)",
              1,
              "rgba(127,29,29,0.92)",
            ],
          }}
        />
      </SourceComp>

      {/* 2. Unselected route lines */}
      <SourceComp id="routes-unselected-source" type="geojson" data={unselectedGeoJson}>
        <LayerComp
          id="routes-unselected"
          type="line"
          layout={{ "line-join": "round", "line-cap": "round" }}
          paint={{
            "line-color": "#64748b",
            "line-width": 3.5,
            "line-opacity": 0.6,
            "line-dasharray": [2, 1.5],
          }}
        />
      </SourceComp>

      {/* 3. Selected route colored by risk_segments */}
      <SourceComp id="route-selected-risk-source" type="geojson" data={selectedRiskGeoJson}>
        <LayerComp
          id="route-selected-casing"
          type="line"
          layout={{ "line-join": "round", "line-cap": "round" }}
          paint={{
            "line-color": "#ffffff",
            "line-width": 8.5,
            "line-opacity": 0.9,
          }}
        />
        <LayerComp
          id="route-selected-risk"
          type="line"
          layout={{ "line-join": "round", "line-cap": "round" }}
          paint={{
            "line-width": 5.5,
            "line-color": [
              "match",
              ["get", "level"],
              0,
              RISK_LEVEL_META[0].colorHex,
              1,
              RISK_LEVEL_META[1].colorHex,
              2,
              RISK_LEVEL_META[2].colorHex,
              3,
              RISK_LEVEL_META[3].colorHex,
              4,
              RISK_LEVEL_META[4].colorHex,
              "#15803d",
            ],
          }}
        />
      </SourceComp>

      {/* 4. Checkpoint markers */}
      <SourceComp id="checkpoints-source" type="geojson" data={checkpointsGeoJson}>
        <LayerComp
          id="checkpoints-circle"
          type="circle"
          paint={{
            "circle-radius": ["interpolate", ["linear"], ["zoom"], 3, 4.5, 7, 6.5, 11, 8.5],
            "circle-stroke-width": 1.8,
            "circle-stroke-color": "#ffffff",
            "circle-color": [
              "match",
              ["get", "level"],
              0,
              RISK_LEVEL_META[0].colorHex,
              1,
              RISK_LEVEL_META[1].colorHex,
              2,
              RISK_LEVEL_META[2].colorHex,
              3,
              RISK_LEVEL_META[3].colorHex,
              4,
              RISK_LEVEL_META[4].colorHex,
              "#15803d",
            ],
          }}
        />
      </SourceComp>

      {/* Origin & Destination pins */}
      {origin && (
        <MarkerComp longitude={origin.lng} latitude={origin.lat} anchor="bottom">
          <div className="rounded-full border-2 border-white bg-slate-900 px-2 py-0.5 text-[11px] font-bold text-white shadow">
            Origin
          </div>
        </MarkerComp>
      )}
      {destination && (
        <MarkerComp longitude={destination.lng} latitude={destination.lat} anchor="bottom">
          <div className="rounded-full border-2 border-white bg-sky-700 px-2 py-0.5 text-[11px] font-bold text-white shadow">
            Dest
          </div>
        </MarkerComp>
      )}

      {/* Checkpoint Popup */}
      {selectedCheckpoint && (
        <PopupComp
          longitude={selectedCheckpoint.lng}
          latitude={selectedCheckpoint.lat}
          anchor="bottom"
          offset={12}
          closeOnClick={false}
          onClose={() => onSelectCheckpoint(null)}
        >
          <div className="min-w-[210px] space-y-1.5 p-1 text-xs text-slate-900">
            <div className="flex items-center justify-between gap-2">
              <span className="font-bold">Mile {selectedCheckpoint.mile.toFixed(0)}</span>
              <RiskChip level={selectedCheckpoint.risk.level} />
            </div>
            <p className="text-[11px] text-slate-600">
              ETA: {formatLocalTimestamp(selectedCheckpoint.eta_local, selectedCheckpoint.tz)}
            </p>
            <div className="grid grid-cols-3 gap-1 rounded bg-slate-100 p-1.5 text-center text-[11px]">
              <div>
                <span className="block text-[10px] text-slate-500">Wind</span>
                <strong>{selectedCheckpoint.weather.wind_mph.toFixed(0)} mph</strong>
              </div>
              <div>
                <span className="block text-[10px] text-slate-500">Rain</span>
                <strong>{selectedCheckpoint.weather.rain_in_hr.toFixed(2)}&quot;</strong>
              </div>
              <div>
                <span className="block text-[10px] text-slate-500">Snow</span>
                <strong>{selectedCheckpoint.weather.snow_in_hr.toFixed(2)}&quot;</strong>
              </div>
            </div>
            {selectedCheckpoint.risk.reasons.length > 0 && (
              <ul className="space-y-0.5 text-[11px] text-slate-700">
                {selectedCheckpoint.risk.reasons.map((reason, idx) => (
                  <li key={idx}>• {reason}</li>
                ))}
              </ul>
            )}
          </div>
        </PopupComp>
      )}
    </>
  );

  return (
    <div className="relative h-full w-full">
      {useMapbox ? (
        <MapboxMap
          ref={(instance: MapboxMapRef | null) => {
            mapInstanceRef.current =
              (instance?.getMap() as unknown as GenericMapHandle | undefined) ?? null;
          }}
          mapboxAccessToken={MAPBOX_PUBLIC_TOKEN}
          mapStyle="mapbox://styles/mapbox/light-v11"
          initialViewState={{
            longitude: -96.5,
            latitude: 39.5,
            zoom: 3.8,
          }}
          interactiveLayerIds={["checkpoints-circle", "routes-unselected"]}
          onLoad={() => {
            setMapReady(true);
            fitAllRoutes();
          }}
          onClick={handleMapClick}
          style={{ width: "100%", height: "100%" }}
        >
          {mapChildren}
        </MapboxMap>
      ) : (
        <MaplibreMap
          ref={(instance: MaplibreMapRef | null) => {
            mapInstanceRef.current =
              (instance?.getMap() as unknown as GenericMapHandle | undefined) ?? null;
          }}
          mapStyle={FALLBACK_RASTER_STYLE}
          initialViewState={{
            longitude: -96.5,
            latitude: 39.5,
            zoom: 3.8,
          }}
          interactiveLayerIds={["checkpoints-circle", "routes-unselected"]}
          onLoad={() => {
            setMapReady(true);
            fitAllRoutes();
          }}
          onClick={handleMapClick}
          style={{ width: "100%", height: "100%" }}
        >
          {mapChildren}
        </MaplibreMap>
      )}

      {/* Risk Legend */}
      <div className="pointer-events-auto absolute left-3 top-3 rounded-xl border border-slate-200/90 bg-white/95 px-3 py-2 shadow-sm backdrop-blur">
        <p className="text-[10px] font-bold uppercase tracking-wide text-slate-500">Risk Legend</p>
        <div className="mt-1 flex flex-wrap gap-2 text-[11px] font-medium text-slate-800">
          {([0, 1, 2, 3, 4] as const).map((lvl) => (
            <span key={lvl} className="inline-flex items-center gap-1">
              <span
                className="inline-block h-2.5 w-2.5 rounded-full"
                style={{ backgroundColor: RISK_LEVEL_META[lvl].colorHex }}
                aria-hidden="true"
              />
              {RISK_LEVEL_META[lvl].label}
            </span>
          ))}
        </div>
      </div>

      {/* Docked 0-48h Heatmap Slider */}
      {(heatmap || heatmapLoading) && (
        <div className="pointer-events-none absolute inset-x-3 bottom-4 z-10 mx-auto max-w-2xl">
          <TimeSlider
            baseTimeUtcIso={heatmap?.base_time ?? departureUtcIso ?? new Date().toISOString()}
            maxHour={(heatmap?.hours ?? 49) - 1}
            visible={heatmapVisible}
            metric={metric}
            isLoading={heatmapLoading}
            onToggleVisible={() => setHeatmapVisible((v) => !v)}
            onMetricChange={setMetric}
            onHourScrub={applyHourToMap}
          />
        </div>
      )}
    </div>
  );
}
