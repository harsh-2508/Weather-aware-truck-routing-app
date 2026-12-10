import { useMutation, useQuery } from "@tanstack/react-query";
import type { AnalyzeRequest, AnalyzeResponse, HeatmapResponse } from "../types/api";
import { fetchAnalysisHeatmap, postAnalyzeTrip } from "./client";

export function useAnalyzeTripMutation() {
  return useMutation<AnalyzeResponse, Error, AnalyzeRequest>({
    mutationFn: postAnalyzeTrip,
  });
}

export function useHeatmapQuery(analysisId: string | null) {
  return useQuery<HeatmapResponse, Error>({
    queryKey: ["heatmap", analysisId],
    queryFn: () => fetchAnalysisHeatmap(analysisId!),
    enabled: Boolean(analysisId),
    staleTime: 15 * 60 * 1000,
    retry: 1,
  });
}
