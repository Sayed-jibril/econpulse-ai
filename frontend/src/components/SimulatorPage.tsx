import { useEffect, useState } from "react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { RotateCcw, TrendingDown, TrendingUp } from "lucide-react";
import { api } from "../api";
import type { AssetSummary, SimPoint } from "../types";

interface SimulatorPageProps {
  asset: AssetSummary;
}

export function SimulatorPage({ asset }: SimulatorPageProps) {
  const [newsShock, setNewsShock] = useState(0);
  const [weatherDelta, setWeatherDelta] = useState(0);
  const [toneDelta, setToneDelta] = useState(0);
  const [volMult, setVolMult] = useState(1.0);
  const [latestPrice, setLatestPrice] = useState<number>(0);
  const [points, setPoints] = useState<SimPoint[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    let active = true;
    setLoading(true);
    api
      .simulate(asset.id, {
        news_shock_delta: newsShock,
        weather_temp_delta: weatherDelta,
        gdelt_tone_delta: toneDelta,
        vol_multiplier: volMult,
      })
      .then((res) => {
        if (!active) return;
        setLatestPrice(res.latest_price);
        setPoints(res.points);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [asset.id, newsShock, weatherDelta, toneDelta, volMult]);

  const applyPreset = (preset: "reset" | "supply" | "slump") => {
    if (preset === "reset") {
      setNewsShock(0);
      setWeatherDelta(0);
      setToneDelta(0);
      setVolMult(1.0);
    } else if (preset === "supply") {
      setNewsShock(1.0);
      setWeatherDelta(2.0);
      setToneDelta(-2.5);
      setVolMult(1.6);
    } else {
      setNewsShock(-0.9);
      setWeatherDelta(0);
      setToneDelta(-1.5);
      setVolMult(1.3);
    }
  };

  const chartData = [
    {
      label: "Spot",
      currentP50: latestPrice,
      simP50: latestPrice,
      simBand: [latestPrice, latestPrice] as [number, number],
    },
    ...points.map((p) => ({
      label: `W+${p.horizon_week}`,
      currentP50: p.current_p50,
      simP50: p.sim_p50,
      simBand: [p.sim_p10, p.sim_p90] as [number, number],
    })),
  ];

  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
      {/* Left Control Panel */}
      <div className="ep-card rounded-lg p-4 sm:p-5 lg:col-span-4">
        <h3 className="text-sm font-semibold text-slate-100">Scenario Presets</h3>
        <p className="mt-0.5 text-xs text-slate-400">
          Re-runs LightGBM quantile models in real time
        </p>

        <div className="mt-3 grid grid-cols-3 gap-2">
          <button
            type="button"
            onClick={() => applyPreset("reset")}
            className="ep-btn-secondary flex items-center justify-center gap-1.5 rounded-md px-2.5 py-2 text-xs font-medium transition-colors"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            <span>Reset</span>
          </button>
          <button
            type="button"
            onClick={() => applyPreset("supply")}
            className="flex items-center justify-center gap-1 whitespace-nowrap rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2 py-2 text-xs font-medium text-emerald-300 transition-colors hover:bg-emerald-500/20"
          >
            <TrendingUp className="h-3.5 w-3.5" />
            <span>Supply +</span>
          </button>
          <button
            type="button"
            onClick={() => applyPreset("slump")}
            className="flex items-center justify-center gap-1 whitespace-nowrap rounded-md border border-rose-500/30 bg-rose-500/10 px-2 py-2 text-xs font-medium text-rose-300 transition-colors hover:bg-rose-500/20"
          >
            <TrendingDown className="h-3.5 w-3.5" />
            <span>Slump -</span>
          </button>
        </div>

        <div className="my-5 border-t border-slate-800/80" />

        <h4 className="mb-4 text-xs font-semibold uppercase tracking-wider text-slate-400">
          Exogenous Shock Levers
        </h4>

        <div className="space-y-5">
          <div>
            <div className="mb-1.5 flex items-center justify-between text-xs">
              <span className="font-medium text-slate-200">News / Supply Shock</span>
              <span className="font-mono-num font-semibold text-sky-400">
                {newsShock >= 0 ? "+" : ""}
                {newsShock.toFixed(1)}
              </span>
            </div>
            <input
              aria-label="News or supply shock delta"
              type="range"
              min={-1.5}
              max={1.5}
              step={0.1}
              value={newsShock}
              onChange={(e) => setNewsShock(parseFloat(e.target.value))}
              className="ep-slider w-full"
            />
            <div className="mt-1 flex justify-between text-[10.5px] text-slate-500">
              <span>-1.5 Glut</span>
              <span>0.0 Neutral</span>
              <span>+1.5 Disruption</span>
            </div>
          </div>

          <div>
            <div className="mb-1.5 flex items-center justify-between text-xs">
              <span className="font-medium text-slate-200">Temp Anomaly Delta (°C)</span>
              <span className="font-mono-num font-semibold text-sky-400">
                {weatherDelta >= 0 ? "+" : ""}
                {weatherDelta.toFixed(1)}°C
              </span>
            </div>
            <input
              aria-label="Temperature anomaly delta"
              type="range"
              min={-5}
              max={5}
              step={0.5}
              value={weatherDelta}
              onChange={(e) => setWeatherDelta(parseFloat(e.target.value))}
              className="ep-slider w-full"
            />
          </div>

          <div>
            <div className="mb-1.5 flex items-center justify-between text-xs">
              <span className="font-medium text-slate-200">GDELT Media Tone Shift</span>
              <span className="font-mono-num font-semibold text-sky-400">
                {toneDelta >= 0 ? "+" : ""}
                {toneDelta.toFixed(1)}
              </span>
            </div>
            <input
              aria-label="GDELT media tone shift"
              type="range"
              min={-5}
              max={5}
              step={0.5}
              value={toneDelta}
              onChange={(e) => setToneDelta(parseFloat(e.target.value))}
              className="ep-slider w-full"
            />
          </div>

          <div>
            <div className="mb-1.5 flex items-center justify-between text-xs">
              <span className="font-medium text-slate-200">Volatility Multiplier</span>
              <span className="font-mono-num font-semibold text-sky-400">
                {volMult.toFixed(1)}x
              </span>
            </div>
            <input
              aria-label="Volatility regime multiplier"
              type="range"
              min={0.5}
              max={2.5}
              step={0.1}
              value={volMult}
              onChange={(e) => setVolMult(parseFloat(e.target.value))}
              className="ep-slider w-full"
            />
          </div>
        </div>
      </div>

      {/* Right Visualization & Table */}
      <div className="space-y-4 sm:space-y-5 lg:col-span-8">
        <div className="ep-card rounded-lg p-4 sm:p-5">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h3 className="text-sm font-semibold text-slate-100">
                Current Forecast vs. Simulated Scenario
              </h3>
              <p className="text-xs text-slate-400">
                Comparing baseline LightGBM P50 against shock-adjusted simulation
              </p>
            </div>
            {loading && (
              <span className="font-mono-num text-[11px] text-sky-400">Computing...</span>
            )}
          </div>

          <div className="h-[290px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={chartData} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
                <CartesianGrid stroke="var(--ep-grid)" strokeDasharray="3 3" vertical={false} />
                <XAxis
                  dataKey="label"
                  tick={{ fill: "var(--ep-text-muted)", fontSize: 11.5 }}
                  axisLine={{ stroke: "var(--ep-grid)" }}
                  tickLine={false}
                />
                <YAxis
                  domain={["auto", "auto"]}
                  tick={{ fill: "var(--ep-text-muted)", fontSize: 11 }}
                  axisLine={false}
                  tickLine={false}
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
                />
                <Area
                  type="monotone"
                  dataKey="simBand"
                  stroke="none"
                  fill="#10B981"
                  fillOpacity={0.14}
                  name="Simulated P10–P90"
                />
                <Line
                  type="monotone"
                  dataKey="currentP50"
                  stroke="#60A5FA"
                  strokeWidth={2}
                  strokeDasharray="5 4"
                  dot={{ r: 3.5, fill: "#60A5FA" }}
                  name="Current Shock P50"
                />
                <Line
                  type="monotone"
                  dataKey="simP50"
                  stroke="#10B981"
                  strokeWidth={2.5}
                  dot={{ r: 4, fill: "#10B981" }}
                  name="Simulated P50"
                />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="ep-card rounded-lg p-4 sm:p-5">
          <h3 className="mb-3 text-sm font-semibold text-slate-100">
            Horizon Comparison ({asset.unit})
          </h3>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-[11px] uppercase tracking-wider text-slate-400">
                  <th className="py-2 pr-3 font-medium">Horizon</th>
                  <th className="py-2 pr-3 font-medium">Target Date</th>
                  <th className="py-2 pr-3 text-right font-medium">Current P50</th>
                  <th className="py-2 pr-3 text-right font-medium">Sim P10</th>
                  <th className="py-2 pr-3 text-right font-medium">Sim P50</th>
                  <th className="py-2 pr-3 text-right font-medium">Sim P90</th>
                  <th className="py-2 text-right font-medium">Scenario Delta</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {points.map((pt) => {
                  const pos = pt.delta_pct >= 0;
                  return (
                    <tr key={pt.horizon_week} className="ep-tr">
                      <td className="py-2.5 pr-3 font-mono-num font-medium text-slate-200">
                        W+{pt.horizon_week}
                      </td>
                      <td className="py-2.5 pr-3 font-mono-num text-slate-400">
                        {pt.target_date}
                      </td>
                      <td className="py-2.5 pr-3 text-right font-mono-num text-slate-300">
                        {pt.current_p50.toFixed(2)}
                      </td>
                      <td className="py-2.5 pr-3 text-right font-mono-num text-slate-400">
                        {pt.sim_p10.toFixed(2)}
                      </td>
                      <td className="py-2.5 pr-3 text-right font-mono-num font-semibold text-emerald-300">
                        {pt.sim_p50.toFixed(2)}
                      </td>
                      <td className="py-2.5 pr-3 text-right font-mono-num text-slate-400">
                        {pt.sim_p90.toFixed(2)}
                      </td>
                      <td className="py-2.5 text-right font-mono-num">
                        <span
                          className={`rounded px-1.5 py-0.5 text-[11px] font-medium ${
                            Math.abs(pt.delta_pct) < 0.01
                              ? "ep-badge-neutral"
                              : pos
                                ? "bg-emerald-500/15 text-emerald-500"
                                : "bg-rose-500/15 text-rose-500"
                          }`}
                        >
                          {pt.delta_pct >= 0 ? "+" : ""}
                          {pt.delta_pct.toFixed(2)}%
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
