import { useEffect, useState } from "react";
import {
  CartesianGrid,
  Cell,
  LabelList,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";
import { api } from "../api";
import type { AssetSummary, MacroResponse } from "../types";

interface MacroLabPageProps {
  asset: AssetSummary;
}

function corrCellStyle(val: number): string {
  if (val >= 0.99) return "ep-corr-diag";
  if (val >= 0.5) return "bg-emerald-500/20 text-emerald-500";
  if (val >= 0.2) return "bg-emerald-500/10 text-emerald-500";
  if (val <= -0.5) return "bg-rose-500/20 text-rose-500";
  if (val <= -0.2) return "bg-rose-500/10 text-rose-500";
  return "ep-corr-neutral";
}

export function MacroLabPage({ asset }: MacroLabPageProps) {
  const [data, setData] = useState<MacroResponse | null>(null);

  useEffect(() => {
    api.getMacro().then(setData);
  }, []);

  if (!data) {
    return (
      <div className="ep-card ep-text-secondary rounded-lg p-6 text-xs">
        Computing cross-asset macro correlations and volatility regimes...
      </div>
    );
  }

  const symbols = data.correlation_matrix.map((r) => String(r.symbol));

  const scatterData = data.risk_return.map((item) => ({
    ...item,
    shortSymbol: item.symbol.replace("=F", "").replace("=X", ""),
  }));

  return (
    <div className="space-y-5">
      {/* Top 2-Column: Correlation Heatmap + Risk/Return Frontier */}
      <div className="grid grid-cols-1 gap-4 sm:gap-5 xl:grid-cols-12">
        <div className="ep-card rounded-lg p-4 sm:p-5 xl:col-span-6">
          <div className="mb-3">
            <h3 className="text-sm font-semibold text-slate-100">
              Cross-Asset Weekly Log-Return Correlation Matrix
            </h3>
            <p className="mt-0.5 text-xs text-slate-400">
              Measures macro spillover between energy, agriculture, and FX benchmarks
            </p>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-center text-[11px]">
              <thead>
                <tr>
                  <th className="py-2 pr-2 text-left font-medium text-slate-400">Ticker</th>
                  {symbols.map((sym) => (
                    <th key={sym} className="px-1.5 py-2 font-mono-num font-medium text-slate-400">
                      {sym.replace("=F", "").replace("=X", "")}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {data.correlation_matrix.map((row) => (
                  <tr key={String(row.asset_id)}>
                    <td className="py-2 pr-2 text-left font-mono-num font-semibold text-slate-200">
                      {String(row.symbol).replace("=F", "").replace("=X", "")}
                    </td>
                    {symbols.map((colSym) => {
                      const val = Number(row[colSym] ?? 0);
                      return (
                        <td key={colSym} className="p-1">
                          <div
                            className={`rounded px-1.5 py-1.5 font-mono-num font-medium ${corrCellStyle(val)}`}
                          >
                            {val.toFixed(2)}
                          </div>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="ep-card rounded-lg p-4 sm:p-5 xl:col-span-6">
          <div className="mb-3">
            <h3 className="text-sm font-semibold text-slate-100">
              Risk–Return Frontier (12W Annualized Vol vs. 4W Expected Return)
            </h3>
            <p className="mt-0.5 text-xs text-slate-400">
              Shock-adjusted 4-week upside/downside against realized annualized volatility
            </p>
          </div>

          <div className="h-[260px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ScatterChart margin={{ top: 12, right: 20, bottom: 12, left: 0 }}>
                <CartesianGrid stroke="var(--ep-grid)" strokeDasharray="3 3" />
                <XAxis
                  type="number"
                  dataKey="ann_volatility_pct"
                  name="Ann. Volatility"
                  unit="%"
                  tick={{ fill: "var(--ep-text-muted)", fontSize: 11 }}
                  axisLine={{ stroke: "var(--ep-grid)" }}
                  tickLine={false}
                />
                <YAxis
                  type="number"
                  dataKey="expected_return_4w_pct"
                  name="4W Expected Return"
                  unit="%"
                  tick={{ fill: "var(--ep-text-muted)", fontSize: 11 }}
                  axisLine={false}
                  tickLine={false}
                  width={48}
                />
                <ZAxis range={[90, 140]} />
                <ReferenceLine y={0} stroke="var(--ep-text-muted)" strokeDasharray="3 3" />
                <Tooltip
                  cursor={{ strokeDasharray: "3 3" }}
                  contentStyle={{
                    backgroundColor: "var(--ep-tooltip-bg)",
                    borderColor: "var(--ep-border-strong)",
                    color: "var(--ep-text)",
                    borderRadius: "8px",
                    fontSize: "12px",
                  }}
                  formatter={(value, name) => [`${Number(value).toFixed(2)}%`, String(name)]}
                  labelFormatter={(_, payload) =>
                    payload?.[0]?.payload
                      ? `${payload[0].payload.name} (${payload[0].payload.symbol})`
                      : ""
                  }
                />
                <Scatter data={scatterData} name="Instruments">
                  <LabelList
                    dataKey="shortSymbol"
                    position="top"
                    fill="var(--ep-text-secondary)"
                    fontSize={10.5}
                  />
                  {scatterData.map((item) => (
                    <Cell
                      key={item.asset_id}
                      fill={
                        item.asset_id === asset.id
                          ? "#38BDF8"
                          : item.expected_return_4w_pct >= 0
                            ? "#10B981"
                            : "#F43F5E"
                      }
                    />
                  ))}
                </Scatter>
              </ScatterChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Volatility Regimes & Regional Weather Monitor */}
      <div className="ep-card rounded-lg p-4 sm:p-5">
        <div className="mb-3">
          <h3 className="text-sm font-semibold text-slate-100">
            Volatility Regimes &amp; Regional Weather Anomaly Monitor
          </h3>
          <p className="mt-0.5 text-xs text-slate-400">
            Real-time Open-Meteo 30-day anomalies and volatility regime classification across producing hubs
          </p>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-[11px] uppercase tracking-wider text-slate-400">
                <th className="py-2 pr-3 font-medium">Instrument</th>
                <th className="py-2 pr-3 font-medium">Producing Region</th>
                <th className="py-2 pr-3 text-right font-medium">Spot</th>
                <th className="py-2 pr-3 text-right font-medium">Ann. Vol</th>
                <th className="py-2 pr-3 text-right font-medium">4W Exp. Ret</th>
                <th className="py-2 pr-3 text-center font-medium">Vol Regime</th>
                <th className="py-2 pr-3 text-right font-medium">Temp Anom</th>
                <th className="py-2 text-right font-medium">Precip Anom</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {data.risk_return.map((item) => (
                <tr
                  key={item.asset_id}
                  className={item.asset_id === asset.id ? "bg-sky-500/10" : "ep-tr"}
                >
                  <td className="py-2.5 pr-3 font-medium text-slate-100">
                    {item.name}{" "}
                    <span className="font-mono-num text-[11px] text-slate-500">
                      ({item.symbol})
                    </span>
                  </td>
                  <td className="py-2.5 pr-3 text-slate-400">{item.region}</td>
                  <td className="py-2.5 pr-3 text-right font-mono-num text-slate-200">
                    {item.latest_price.toFixed(2)}
                  </td>
                  <td className="py-2.5 pr-3 text-right font-mono-num text-slate-300">
                    {item.ann_volatility_pct.toFixed(1)}%
                  </td>
                  <td
                    className={`py-2.5 pr-3 text-right font-mono-num font-medium ${
                      item.expected_return_4w_pct >= 0 ? "text-emerald-400" : "text-rose-400"
                    }`}
                  >
                    {item.expected_return_4w_pct >= 0 ? "+" : ""}
                    {item.expected_return_4w_pct.toFixed(2)}%
                  </td>
                  <td className="py-2.5 pr-3 text-center">
                    <span
                      className={`rounded px-2 py-0.5 text-[11px] font-medium ${
                        item.regime === "Elevated"
                          ? "bg-amber-500/15 text-amber-300"
                          : item.regime === "Low"
                            ? "bg-emerald-500/15 text-emerald-300"
                            : "ep-badge-neutral"
                      }`}
                    >
                      {item.regime}
                    </span>
                  </td>
                  <td className="py-2.5 pr-3 text-right font-mono-num whitespace-nowrap text-slate-300">
                    {item.temp_anomaly_c >= 0 ? "+" : ""}
                    {item.temp_anomaly_c.toFixed(2)} °C
                  </td>
                  <td className="py-2.5 text-right font-mono-num whitespace-nowrap text-slate-400">
                    {item.precip_anomaly_mm >= 0 ? "+" : ""}
                    {item.precip_anomaly_mm.toFixed(2)} mm
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
