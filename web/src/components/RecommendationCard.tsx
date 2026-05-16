import type { Candidate, Recommendation } from "../types";
import { InterpretedBrief } from "./InterpretedBrief";
import { RejectedAlternatives } from "./RejectedAlternatives";

interface Props {
  recommendation: Recommendation;
}

const FLAG_LABELS: Record<string, string> = {
  bundled_for_scale: "Bundled for scale",
  low_inventory_confidence: "Low inventory confidence",
};

const FLAG_STYLES: Record<string, string> = {
  bundled_for_scale: "bg-indigo-100 text-indigo-800 border-indigo-200",
  low_inventory_confidence: "bg-amber-100 text-amber-800 border-amber-200",
};

export function RecommendationCard({ recommendation }: Props) {
  const { interpreted_brief, selected, rejected, rationale, flags } = recommendation;
  const isBundle = selected.length > 1;
  const kpiLabel = interpreted_brief.primary_kpi === "ctr" ? "CTR" : "In-view rate";

  return (
    <div className="bg-white rounded-lg border border-slate-200 p-5 space-y-4 overflow-y-auto">
      <InterpretedBrief brief={interpreted_brief} />

      <div className="border-t border-slate-200 pt-3 space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-xs uppercase tracking-wide text-slate-500 font-medium">
            {isBundle ? "Selected bundle" : "Selected"}
          </h3>
          {isBundle && (
            <span
              className={`text-[10px] px-2 py-0.5 rounded-full border ${FLAG_STYLES.bundled_for_scale}`}
            >
              {FLAG_LABELS.bundled_for_scale}
            </span>
          )}
        </div>
        <ul className="space-y-3">
          {selected.map((c) => (
            <SelectedRow key={c.product_id} candidate={c} kpiLabel={kpiLabel} />
          ))}
        </ul>
      </div>

      <RejectedAlternatives rejected={rejected} />

      <div className="border-t border-slate-200 pt-3">
        <h3 className="text-xs uppercase tracking-wide text-slate-500 font-medium mb-1">
          Rationale
        </h3>
        <p className="text-sm text-slate-700 leading-relaxed">{rationale}</p>
      </div>

      {flags.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {flags.map((f) => (
            <span
              key={f}
              className={`text-[11px] px-2 py-0.5 rounded-full border ${
                FLAG_STYLES[f] ?? "bg-slate-100 text-slate-700 border-slate-200"
              }`}
            >
              {FLAG_LABELS[f] ?? f}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

function SelectedRow({ candidate, kpiLabel }: { candidate: Candidate; kpiLabel: string }) {
  const kpiValue =
    kpiLabel === "CTR" ? candidate.benchmark.ctr : candidate.benchmark.in_view_rate;
  const cleared = candidate.risk_adjusted_imps >= candidate.required_imps;

  return (
    <li className="rounded-md border border-slate-200 p-3 space-y-2">
      <div className="flex items-baseline justify-between">
        <span className="font-semibold text-slate-900">{candidate.product_name}</span>
        <span className="text-sm text-slate-500">${candidate.cpm.toFixed(0)} CPM</span>
      </div>

      <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-xs">
        <Metric label={`${kpiLabel} benchmark`} value={fmtPct(kpiValue)} />
        <Metric label="Estimated imps" value={candidate.estimated_impressions.toLocaleString()} />
        <Metric
          label="Risk-adjusted imps"
          value={candidate.risk_adjusted_imps.toLocaleString()}
          tone={cleared ? "good" : "warn"}
        />
        <Metric
          label="Required imps"
          value={candidate.required_imps > 0 ? candidate.required_imps.toLocaleString() : "—"}
        />
      </div>
    </li>
  );
}

function Metric({
  label,
  value,
  tone,
}: {
  label: string;
  value: string;
  tone?: "good" | "warn";
}) {
  const valueClass =
    tone === "good"
      ? "text-emerald-700 font-semibold"
      : tone === "warn"
        ? "text-amber-700 font-semibold"
        : "text-slate-900 font-medium";
  return (
    <div className="contents">
      <span className="text-slate-500">{label}</span>
      <span className={valueClass}>{value}</span>
    </div>
  );
}

function fmtPct(x: number): string {
  return `${(x * 100).toFixed(2)}%`;
}
