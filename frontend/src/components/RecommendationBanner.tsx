import { AlertOctagon, ShieldCheck } from "lucide-react";
import type { Recommendation } from "../types/api";

interface RecommendationBannerProps {
  recommendation: Recommendation;
}

export function RecommendationBanner({ recommendation }: RecommendationBannerProps) {
  const noSafe = recommendation.status === "no_safe_route";

  return (
    <section
      aria-label="Route recommendation"
      className={`rounded-xl border p-3.5 ${
        noSafe
          ? "border-rose-300 bg-rose-50 text-rose-950"
          : "border-emerald-300 bg-emerald-50 text-emerald-950"
      }`}
    >
      <div className="flex items-start gap-2.5">
        {noSafe ? (
          <AlertOctagon className="mt-0.5 h-5 w-5 shrink-0 text-rose-700" aria-hidden="true" />
        ) : (
          <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-emerald-700" aria-hidden="true" />
        )}
        <div className="min-w-0 flex-1">
          <p className="text-xs font-bold uppercase tracking-wide">
            {noSafe
              ? `No Safe Route — Least Hazardous: ${recommendation.recommended_label}`
              : `Recommended: ${recommendation.recommended_label}`}
          </p>
          <p className="mt-1 text-sm leading-snug">{recommendation.reason}</p>
          {recommendation.message && (
            <p className="mt-1.5 text-xs font-medium text-rose-900">{recommendation.message}</p>
          )}
        </div>
      </div>
    </section>
  );
}
