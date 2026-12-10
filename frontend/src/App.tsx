import { lazy, Suspense, useMemo, useState } from "react";
import { AlertTriangle, FlaskConical, RefreshCw, Truck } from "lucide-react";
import { useAnalyzeTripMutation, useHeatmapQuery } from "./api/hooks";
import { CheckpointTable } from "./components/CheckpointTable";
import { RecommendationBanner } from "./components/RecommendationBanner";
import { RouteCard } from "./components/RouteCard";
import { TripForm } from "./features/search/TripForm";
import type { AnalyzeRequest, AnalyzeResponse, Checkpoint } from "./types/api";

const RouteMap = lazy(() => import("./features/map/RouteMap"));

export default function App() {
  const analyzeMutation = useAnalyzeTripMutation();
  const [lastRequest, setLastRequest] = useState<AnalyzeRequest | null>(null);
  const [analysis, setAnalysis] = useState<AnalyzeResponse | null>(null);
  const [selectedRouteId, setSelectedRouteId] = useState<string | null>(null);
  const [selectedCheckpoint, setSelectedCheckpoint] = useState<Checkpoint | null>(null);
  const [mobilePanelOpen, setMobilePanelOpen] = useState(true);

  const heatmapQuery = useHeatmapQuery(analysis?.analysis_id ?? null);

  const handleAnalyze = (req: AnalyzeRequest) => {
    setLastRequest(req);
    setSelectedCheckpoint(null);
    analyzeMutation.mutate(req, {
      onSuccess: (data) => {
        setAnalysis(data);
        setSelectedRouteId(data.recommendation.recommended_route_id);
      },
    });
  };

  const selectedRoute = useMemo(() => {
    if (!analysis) return null;
    return analysis.routes.find((r) => r.id === selectedRouteId) ?? analysis.routes[0] ?? null;
  }, [analysis, selectedRouteId]);

  const fastestRouteId = useMemo(() => {
    if (!analysis?.routes.length) return null;
    return analysis.routes.reduce((best, r) => (r.duration_s < best.duration_s ? r : best)).id;
  }, [analysis]);

  const lowestRiskRouteId = useMemo(() => {
    if (!analysis?.routes.length) return null;
    return analysis.routes.reduce((best, r) =>
      r.summary.avg_risk < best.summary.avg_risk ? r : best,
    ).id;
  }, [analysis]);

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-slate-100 md:flex-row">
      {/* Left Panel (~400px desktop, collapsible sheet on mobile) */}
      <aside
        className={`z-20 flex w-full shrink-0 flex-col border-b border-slate-200 bg-slate-50 md:h-full md:w-[410px] md:border-b-0 md:border-r ${
          mobilePanelOpen ? "max-h-[62vh] md:max-h-none" : "h-auto md:h-full"
        }`}
      >
        <header className="flex items-center justify-between border-b border-slate-200 bg-white px-4 py-3">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 text-white">
              <Truck className="h-4 w-4" aria-hidden="true" />
            </div>
            <div>
              <h1 className="text-sm font-bold text-slate-900">RouteWeather</h1>
              <p className="text-[11px] text-slate-500">ETA-Aware Truck Safety</p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {analysis?.scenario_active && (
              <span className="inline-flex items-center gap-1 rounded-full border border-purple-300 bg-purple-50 px-2.5 py-0.5 text-[11px] font-semibold text-purple-900">
                <FlaskConical className="h-3 w-3" aria-hidden="true" /> Simulated weather
              </span>
            )}
            <button
              type="button"
              onClick={() => setMobilePanelOpen((o) => !o)}
              className="rounded-md border border-slate-200 px-2 py-1 text-xs font-medium text-slate-700 md:hidden"
            >
              {mobilePanelOpen ? "Map" : "Controls"}
            </button>
          </div>
        </header>

        <div
          className={`flex-1 space-y-4 overflow-y-auto p-4 ${
            mobilePanelOpen ? "block" : "hidden md:block"
          }`}
        >
          <TripForm isLoading={analyzeMutation.isPending} onSubmit={handleAnalyze} />

          {/* Error state with retry */}
          {analyzeMutation.isError && (
            <div
              role="alert"
              className="rounded-xl border border-red-300 bg-red-50 p-3.5 text-xs text-red-900"
            >
              <p className="font-bold">Could not analyze routes</p>
              <p className="mt-1">{analyzeMutation.error.message}</p>
              {lastRequest && (
                <button
                  type="button"
                  onClick={() => handleAnalyze(lastRequest)}
                  className="mt-2 inline-flex items-center gap-1 rounded-md bg-red-800 px-2.5 py-1 text-xs font-semibold text-white hover:bg-red-900"
                >
                  <RefreshCw className="h-3 w-3" aria-hidden="true" /> Retry
                </button>
              )}
            </div>
          )}

          {/* Loading skeleton */}
          {analyzeMutation.isPending && (
            <div className="space-y-2.5" aria-busy="true" aria-label="Loading route analysis">
              <div className="h-16 animate-pulse rounded-xl bg-slate-200" />
              <div className="h-32 animate-pulse rounded-xl bg-slate-200" />
              <div className="h-32 animate-pulse rounded-xl bg-slate-200" />
            </div>
          )}

          {/* Empty state */}
          {!analysis && !analyzeMutation.isPending && !analyzeMutation.isError && (
            <div className="rounded-xl border border-dashed border-slate-300 bg-white p-4 text-center text-xs text-slate-600">
              Choose an origin, destination, departure time, and load weight above to score up to 3
              routes at each checkpoint&apos;s predicted ETA.
            </div>
          )}

          {/* Results */}
          {analysis && !analyzeMutation.isPending && (
            <div className="space-y-3.5">
              {analysis.warnings.length > 0 && (
                <div className="space-y-1.5">
                  {analysis.warnings.map((w, idx) => (
                    <div
                      key={idx}
                      className="flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-950"
                    >
                      <AlertTriangle
                        className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-700"
                        aria-hidden="true"
                      />
                      <span>{w}</span>
                    </div>
                  ))}
                </div>
              )}

              <RecommendationBanner recommendation={analysis.recommendation} />

              <div className="space-y-2.5">
                {analysis.routes.map((route) => (
                  <RouteCard
                    key={route.id}
                    route={route}
                    isSelected={selectedRoute?.id === route.id}
                    isRecommended={analysis.recommendation.recommended_route_id === route.id}
                    isFastest={fastestRouteId === route.id}
                    isLowestRisk={lowestRiskRouteId === route.id}
                    onSelect={() => {
                      setSelectedRouteId(route.id);
                      setSelectedCheckpoint(null);
                    }}
                  />
                ))}
              </div>

              {selectedRoute && (
                <CheckpointTable
                  checkpoints={selectedRoute.checkpoints}
                  selectedIndex={selectedCheckpoint?.index ?? null}
                  onSelectCheckpoint={(cp) => setSelectedCheckpoint(cp)}
                />
              )}
            </div>
          )}
        </div>
      </aside>

      {/* Full-height Map Container */}
      <main className="relative min-h-[320px] flex-1">
        <Suspense
          fallback={
            <div className="flex h-full w-full items-center justify-center bg-slate-200 text-sm text-slate-600">
              Loading map…
            </div>
          }
        >
          <RouteMap
            origin={analysis?.origin ?? null}
            destination={analysis?.destination ?? null}
            routes={analysis?.routes ?? []}
            selectedRouteId={selectedRoute?.id ?? null}
            selectedCheckpoint={selectedCheckpoint}
            heatmap={heatmapQuery.data}
            heatmapLoading={heatmapQuery.isFetching}
            departureUtcIso={analysis?.departure_utc ?? null}
            onSelectRoute={(id) => {
              setSelectedRouteId(id);
              setSelectedCheckpoint(null);
            }}
            onSelectCheckpoint={setSelectedCheckpoint}
          />
        </Suspense>
      </main>
    </div>
  );
}
