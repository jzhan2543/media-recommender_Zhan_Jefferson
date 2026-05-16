import type { ClientBrief } from "../types";

const KPI_LABEL: Record<string, string> = {
  ctr: "CTR (click-through rate)",
  in_view_rate: "In-view rate",
};

function fmtUsd(n: number | null): string {
  if (n == null) return "—";
  return `$${n.toLocaleString(undefined, { maximumFractionDigits: 0 })}`;
}

function fmtImps(n: number | null): string {
  if (n == null) return "—";
  return n.toLocaleString();
}

export function InterpretedBrief({ brief }: { brief: ClientBrief }) {
  const rows: [string, string][] = [
    ["Advertiser", brief.advertiser ?? "—"],
    ["Vertical", brief.vertical ?? "—"],
    ["KPI", brief.primary_kpi ? KPI_LABEL[brief.primary_kpi] ?? brief.primary_kpi : "—"],
    ["Geo", brief.geo ?? "—"],
    ["Budget", fmtUsd(brief.budget_usd)],
    ["Impression goal", fmtImps(brief.impression_goal)],
  ];

  return (
    <div>
      <h3 className="text-xs uppercase tracking-wide text-slate-500 font-medium mb-2">
        Interpreted brief
      </h3>
      <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-sm">
        {rows.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-slate-500">{k}</dt>
            <dd className="text-slate-900 font-medium">{v}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
