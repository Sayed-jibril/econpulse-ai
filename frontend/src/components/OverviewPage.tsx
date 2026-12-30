import { useMemo, useState } from "react";
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ArrowDownRight, ArrowUpRight, Minus, ShieldAlert } from "lucide-react";
import type { OverviewResponse } from "../types";

interface OverviewPageProps {
  data: OverviewResponse;
}

type Lookback = "3M" | "6M" | "1Y" | "ALL";

function formatBriefLines(md: string) {
  return md
    .split("\n")
    .filter((l) => l.trim().length > 0)
    .map((line, idx) => {
      if (line.startsWith("### ")) {
        return (
          <h4 key={idx} className="mb-2 text-sm font-semibold text-slate-100">
            {line.replace("### ", "")}
          </h4>
        );
      }
      if (line.startsWith("#### ")) {
        return (
          <h5
            key={idx}
            className="mt-3.5 mb-1.5 text-xs font-semibold uppercase tracking-wider text-sky-400"
          >
            {line.replace("#### ", "")}
          </h5>
        );
      }
      const clean = line.replace(/\*\*/g, "").replace(/\*/g, "").replace(/`/g, "");
      if (line.startsWith("- ")) {
        return (
          <div key={idx} className="mb-1 flex items-start gap-2 text-[12.5px] leading-relaxed text-slate-300">
            <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-sky-400" />
            <span>{clean.slice(2)}</span>
          </div>
        );
      }
      return (
        <p key={idx} className="mb-2 text-[12.5px] leading-relaxed text-slate-300">
          {clean}
        </p>
      );
    });
}

export function OverviewPage({ data }: OverviewPageProps) {
  const [lookback, setLookback] = useState<Lookback>("6M");
  const [showEma, setShowEma] = useState(true);
  const [showBands, setShowBands] = useState(false);
  const { asset, history, forecast_points, attributions, brief_markdown, brief_provider, metrics } =
    data;

  const latestPrice = history.length ? history[history.length - 1].close : 0;
  const prevWeekPrice = history.length > 5 ? history[history.length - 6].close : latestPrice;
  const spotChgPct = prevWeekPrice ? ((latestPrice - prevWeekPrice) / prevWeekPrice) * 100 : 0;

  const h4 = forecast_points.length ? forecast_points[forecast_points.length - 1] : null;
  const shockDeltaPct =
    h4 && latestPrice ? ((h4.shock_p50 - latestPrice) / latestPrice) * 100 : 0;
  const baseDeltaPct =
    h4 && latestPrice ? ((h4.baseline_p50 - latestPrice) / latestPrice) * 100 : 0;
  const decayedShock = metrics?.decayed_news_shock ?? 0;

  const chartData = useMemo(() => {
    const countMap: Record<Lookback, number> = {
      "3M": 65,
      "6M": 130,
      "1Y": 252,
      ALL: history.length,
    };
    const sliced = history.slice(-countMap[lookback]);
    const rows: {
      date: string;
      historical: number | null;
      ema20: number | null;
      bbRange: [number, number] | null;
      baseline: number | null;
      shockP50: number | null;
      bandRange: [number, number] | null;
    }[] = sliced.map((h) => ({
      date: h.date,
      historical: h.close,
      ema20: h.ema20 ?? null,
      bbRange:
        h.bb_lower !== undefined && h.bb_upper !== undefined
          ? [h.bb_lower, h.bb_upper]
          : null,
      baseline: null,
      shockP50: null,
      bandRange: null,
    }));

    if (rows.length > 0 && forecast_points.length > 0) {
      const last = rows[rows.length - 1];
      const anchor = last.historical ?? 0;
      last.baseline = anchor;
      last.shockP50 = anchor;
      last.bandRange = [anchor, anchor];

      for (const fp of forecast_points) {
        rows.push({
          date: fp.target_date,
          historical: null,
          ema20: null,
          bbRange: null,
          baseline: fp.baseline_p50,
          shockP50: fp.shock_p50,
          bandRange: [fp.shock_p10, fp.shock_p90],
        });
      }
    }
    return rows;
  }, [history, forecast_points, lookback]);

  const shapData = useMemo(
    () => [...attributions].sort((a, b) => Math.abs(a.shap_value) - Math.abs(b.shap_value)),
    [attributions]
  );

  return (
    <div className="space-y-4 sm:space-y-5">
      {/* KPI Strip */}
      <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
        <div className="ep-card rounded-lg p-4">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
              Spot Close
            </span>
            <span className="font-mono-num text-[10.5px] text-slate-500">{asset.unit}</span>
          </div>
          <div className="mt-2.5 flex items-baseline justify-between gap-2">
            <span className="font-mono-num text-xl font-semibold text-[#E6E9EE] sm:text-2xl">
              {latestPrice.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
            </span>
            <span
              className={`inline-flex shrink-0 items-center gap-0.5 whitespace-nowrap rounded px-1.5 py-0.5 font-mono-num text-[11px] font-medium ${
                spotChgPct >= 0
                  ? "bg-emerald-500/12 text-emerald-400"
                  : "bg-rose-500/12 text-rose-400"
              }`}
            >
              {spotChgPct >= 0 ? (
                <ArrowUpRight className="h-3 w-3" />
              ) : (
                <ArrowDownRight className="h-3 w-3" />
              )}
              {spotChgPct >= 0 ? "+" : ""}
              {spotChgPct.toFixed(2)}%
            </span>
          </div>
        </div>

        <div className="ep-card rounded-lg p-4">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
              4W Shock P50
            </span>
            <span className="font-mono-num text-[10.5px] text-sky-400/80">LightGBM</span>
          </div>
          <div className="mt-2.5 flex items-baseline justify-between gap-2">
            <span className="font-mono-num text-xl font-semibold text-sky-300 sm:text-2xl">
              {h4 ? h4.shock_p50.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : "—"}
            </span>
            <span
              className={`inline-flex shrink-0 items-center whitespace-nowrap rounded px-1.5 py-0.5 font-mono-num text-[11px] font-medium ${
                shockDeltaPct >= 0
                  ? "bg-emerald-500/12 text-emerald-400"
                  : "bg-rose-500/12 text-rose-400"
              }`}
            >
              {shockDeltaPct >= 0 ? "+" : ""}
              {shockDeltaPct.toFixed(2)}%
            </span>
          </div>
        </div>

        <div className="ep-card rounded-lg p-4">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
              4W Baseline
            </span>
            <span className="font-mono-num text-[10.5px] text-slate-500">AutoETS</span>
          </div>
          <div className="mt-2.5 flex items-baseline justify-between gap-2">
            <span className="font-mono-num text-xl font-semibold text-slate-200 sm:text-2xl">
              {h4 ? h4.baseline_p50.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : "—"}
            </span>
            <span className="shrink-0 whitespace-nowrap rounded bg-white/[0.06] px-1.5 py-0.5 font-mono-num text-[11px] font-medium text-slate-300">
              {baseDeltaPct >= 0 ? "+" : ""}
              {baseDeltaPct.toFixed(2)}%
            </span>
          </div>
        </div>

        <div className="ep-card rounded-lg p-4">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
              News Shock
            </span>
            <span className="font-mono-num text-[10.5px] text-slate-500">Decayed</span>
          </div>
          <div className="mt-2.5 flex items-baseline justify-between gap-2">
            <span className="font-mono-num text-xl font-semibold text-[#E6E9EE] sm:text-2xl">
              {decayedShock >= 0 ? "+" : ""}
              {decayedShock.toFixed(3)}
            </span>
            <span
              className={`inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded px-1.5 py-0.5 text-[11px] font-medium ${
                decayedShock > 0.15
                  ? "bg-amber-500/15 text-amber-300"
                  : decayedShock < -0.15
                    ? "bg-rose-500/15 text-rose-300"
                    : "bg-white/[0.06] text-slate-400"
              }`}
            >
              {Math.abs(decayedShock) > 0.15 ? (
                <ShieldAlert className="h-3 w-3" />
              ) : (
                <Minus className="h-3 w-3" />
              )}
              {decayedShock > 0.15
                ? "Bullish"
                : decayedShock < -0.15
                  ? "Bearish"
                  : "Neutral"}
            </span>
          </div>
        </div>
      </div>

      {/* Main Forecast Fan Chart */}
      <div className="ep-card rounded-lg p-4 sm:p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold text-slate-100">
              Historical Price &amp; 4-Week Probabilistic Forecast
            </h3>
            <p className="mt-0.5 text-xs text-slate-400">
              Shaded P10–P90 LightGBM uncertainty band vs. StatsForecast baseline
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setShowEma((v) => !v)}
              className={`rounded-md border px-2.5 py-1 text-xs font-medium transition-colors ${
                showEma
                  ? "border-amber-500/40 bg-amber-500/15 text-amber-300"
                  : "ep-well ep-text-secondary hover:text-sky-500"
              }`}
            >
              EMA-20
            </button>
            <button
              type="button"
              onClick={() => setShowBands((v) => !v)}
              className={`rounded-md border px-2.5 py-1 text-xs font-medium transition-colors ${
                showBands
                  ? "border-violet-500/40 bg-violet-500/15 text-violet-300"
                  : "ep-well ep-text-secondary hover:text-sky-500"
              }`}
            >
              Bollinger 2σ
            </button>
            <div className="ep-well inline-flex rounded-md p-0.5">
              {(["3M", "6M", "1Y", "ALL"] as Lookback[]).map((opt) => (
                <button
                  key={opt}
                  type="button"
                  onClick={() => setLookback(opt)}
                  className={`rounded px-2.5 py-1 font-mono-num text-xs font-medium transition-colors ${
                    lookback === opt
                      ? "bg-sky-500/20 text-sky-300"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {opt}
                </button>
              ))}
            </div>
          </div>
        </div>

          <div className="h-[340px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={chartData} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
                <CartesianGrid stroke="var(--ep-grid)" strokeDasharray="3 3" vertical={false} />
                <XAxis
                  dataKey="date"
                  tick={{ fill: "var(--ep-text-muted)", fontSize: 11 }}
                  tickLine={false}
                  axisLine={{ stroke: "var(--ep-grid)" }}
                  minTickGap={36}
                />
                <YAxis
                  domain={["auto", "auto"]}
                  tick={{ fill: "var(--ep-text-muted)", fontSize: 11 }}
                  tickLine={false}
                  axisLine={false}
                  width={56}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "var(--ep-tooltip-bg)",
                    borderColor: "var(--ep-border-strong)",
                    color: "var(--ep-text)",
                    borderRadius: "8px",
                    fontSize: "12px",
                  }}
                  labelStyle={{ color: "var(--ep-text-secondary)", marginBottom: "4px" }}
                />
              {showBands && (
                <Area
                  type="monotone"
                  dataKey="bbRange"
                  stroke="none"
                  fill="#A78BFA"
                  fillOpacity={0.1}
                  name="Bollinger 20D ± 2σ"
                  connectNulls={false}
                />
              )}
              <Area
                type="monotone"
                dataKey="bandRange"
                stroke="none"
                fill="#38BDF8"
                fillOpacity={0.14}
                name="P10–P90 Band"
                connectNulls={false}
              />
              <Line
                type="monotone"
                dataKey="historical"
                stroke="#CBD5E1"
                strokeWidth={2}
                dot={false}
                name="Historical Close"
              />
              {showEma && (
                <Line
                  type="monotone"
                  dataKey="ema20"
                  stroke="#F59E0B"
                  strokeWidth={1.5}
                  dot={false}
                  name="EMA-20"
                />
              )}
              <Line
                type="monotone"
                dataKey="baseline"
                stroke="#94A3B8"
                strokeWidth={2}
                strokeDasharray="5 4"
                dot={{ r: 3, fill: "#94A3B8" }}
                name="Statistical Baseline"
              />
              <Line
                type="monotone"
                dataKey="shockP50"
                stroke="#38BDF8"
                strokeWidth={2.5}
                dot={{ r: 4, fill: "#38BDF8" }}
                name="Shock-Adjusted P50"
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-5 border-t border-slate-800/70 pt-3 text-[11.5px] text-slate-400">
          <span className="flex items-center gap-2">
            <span className="h-0.5 w-4 bg-slate-300" /> Historical Close
          </span>
          <span className="flex items-center gap-2">
            <span className="h-0.5 w-4 bg-sky-400" /> Shock-Adjusted P50 (LightGBM)
          </span>
          <span className="flex items-center gap-2">
            <span className="h-0.5 w-4 border-t-2 border-dashed border-slate-400" /> Statistical Baseline (AutoETS)
          </span>
          <span className="flex items-center gap-2">
            <span className="h-2.5 w-4 rounded-sm bg-sky-400/20 ring-1 ring-sky-400/40" /> P10–P90 Confidence Band
          </span>
        </div>
      </div>

      {/* Bottom 2-Column: Executive Brief + SHAP Attribution */}
      <div className="grid grid-cols-1 gap-4 sm:gap-5 lg:grid-cols-12">
        <div className="ep-card rounded-lg p-4 sm:p-5 lg:col-span-7">
          <div className="mb-3 flex items-center justify-between">
            <div>
              <h3 className="text-sm font-semibold text-slate-100">Executive Outlook Brief</h3>
              <p className="text-xs text-slate-400">
                Numbers strictly grounded in Postgres &amp; SHAP calculations
              </p>
            </div>
            <span className="rounded border border-slate-700 bg-slate-800/70 px-2 py-0.5 font-mono-num text-[11px] text-slate-300">
              {brief_provider}
            </span>
          </div>
          <div className="border-t border-slate-800/80 pt-3">
            {brief_markdown ? (
              formatBriefLines(brief_markdown)
            ) : (
              <p className="text-xs text-slate-500">No executive brief generated yet.</p>
            )}
          </div>
        </div>

        <div className="ep-card rounded-lg p-4 sm:p-5 lg:col-span-5">
          <div className="mb-3">
            <h3 className="text-sm font-semibold text-slate-100">
              SHAP Driver Attribution (1W Horizon)
            </h3>
            <p className="text-xs text-slate-400">
              Exact marginal contribution to median forecast ({asset.unit})
            </p>
          </div>
          <div className="h-[280px] w-full">
            <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={shapData}
                  layout="vertical"
                  margin={{ top: 4, right: 24, left: 8, bottom: 4 }}
                >
                  <CartesianGrid stroke="var(--ep-grid)" horizontal={false} />
                  <XAxis
                    type="number"
                    tick={{ fill: "var(--ep-text-muted)", fontSize: 11 }}
                    axisLine={{ stroke: "var(--ep-grid)" }}
                    tickLine={false}
                  />
                  <YAxis
                    type="category"
                    dataKey="feature_group"
                    width={145}
                    tick={{ fill: "var(--ep-text-secondary)", fontSize: 11.5 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <ReferenceLine x={0} stroke="var(--ep-text-muted)" />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "var(--ep-tooltip-bg)",
                      borderColor: "var(--ep-border-strong)",
                      color: "var(--ep-text)",
                      borderRadius: "8px",
                      fontSize: "12px",
                    }}
                  />
                <Bar dataKey="shap_value" radius={[4, 4, 4, 4]} name={`Impact (${asset.unit})`}>
                  {shapData.map((entry, idx) => (
                    <Cell
                      key={idx}
                      fill={entry.shap_value >= 0 ? "#10B981" : "#F43F5E"}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* 4-Horizon Forecast Ladder */}
      {forecast_points.length > 0 && (
        <div className="ep-card rounded-lg p-4 sm:p-5">
          <div className="mb-3 flex items-center justify-between">
            <div>
              <h3 className="ep-text text-sm font-semibold">
                4-Horizon Forecast Ladder ({asset.unit})
              </h3>
              <p className="ep-text-secondary mt-0.5 text-xs">
                Weekly quantile trajectory (P10 / P50 / P90) vs. AutoETS baseline
              </p>
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr
                  className="ep-text-muted border-b text-[11px] uppercase tracking-wider"
                  style={{ borderColor: "var(--ep-border)" }}
                >
                  <th className="py-2 pr-3 font-medium">Horizon</th>
                  <th className="py-2 pr-3 font-medium">Target Date</th>
                  <th className="py-2 pr-3 text-right font-medium">Baseline</th>
                  <th className="py-2 pr-3 text-right font-medium">P10</th>
                  <th className="py-2 pr-3 text-right font-medium">Shock P50</th>
                  <th className="py-2 pr-3 text-right font-medium">P90</th>
                  <th className="py-2 text-right font-medium">80% Width</th>
                </tr>
              </thead>
              <tbody className="divide-y" style={{ borderColor: "var(--ep-border)" }}>
                {forecast_points.map((fp) => (
                  <tr key={fp.horizon_week} className="hover:bg-sky-500/5">
                    <td className="ep-text py-2.5 pr-3 font-mono-num font-semibold">
                      W+{fp.horizon_week}
                    </td>
                    <td className="ep-text-secondary py-2.5 pr-3 font-mono-num">
                      {fp.target_date}
                    </td>
                    <td className="ep-text-secondary py-2.5 pr-3 text-right font-mono-num">
                      {fp.baseline_p50.toFixed(2)}
                    </td>
                    <td className="ep-text-muted py-2.5 pr-3 text-right font-mono-num">
                      {fp.shock_p10.toFixed(2)}
                    </td>
                    <td className="py-2.5 pr-3 text-right font-mono-num font-semibold text-sky-500">
                      {fp.shock_p50.toFixed(2)}
                    </td>
                    <td className="ep-text-muted py-2.5 pr-3 text-right font-mono-num">
                      {fp.shock_p90.toFixed(2)}
                    </td>
                    <td className="ep-text-secondary py-2.5 text-right font-mono-num">
                      {(fp.shock_p90 - fp.shock_p10).toFixed(2)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
