import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Download, Send, Sparkles } from "lucide-react";
import { api } from "../api";
import type { AssetSummary, BacktestRow, DiagnosticsResponse } from "../types";

interface BacktestQaPageProps {
  asset: AssetSummary;
}

interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  provider?: string;
}

const STARTERS = [
  "Why did the 4-week forecast move vs baseline?",
  "Compare all markets — which assets have the strongest upside?",
  "What is the weather impact and news risk for this asset?",
  "What is the Week 4 P10 to P90 confidence range?",
];

export function BacktestQaPage({ asset }: BacktestQaPageProps) {
  const [benchmarks, setBenchmarks] = useState<BacktestRow[]>([]);
  const [diagnostics, setDiagnostics] = useState<DiagnosticsResponse | null>(null);
  const [diagMode, setDiagMode] = useState<"fit" | "residuals">("fit");
  const [messagesByAsset, setMessagesByAsset] = useState<Record<string, ChatMessage[]>>({});
  const [input, setInput] = useState("");
  const [asking, setAsking] = useState(false);

  useEffect(() => {
    api.getBacktests().then((res) => setBenchmarks(res.benchmarks));
  }, []);

  useEffect(() => {
    api.getDiagnostics(asset.id).then(setDiagnostics);
  }, [asset.id]);

  const messages = messagesByAsset[asset.id] ?? [];

  const exportBenchmarksCsv = () => {
    if (!benchmarks.length) return;
    const headers = [
      "Instrument",
      "Symbol",
      "Category",
      "Shock_LGBM_MAE",
      "Baseline_MAE",
      "Shock_LGBM_RMSE",
      "Baseline_RMSE",
      "sMAPE_Pct",
      "Directional_Accuracy_Pct",
    ];
    const rows = benchmarks.map((b) =>
      [
        `"${b.asset_name}"`,
        b.symbol,
        b.category,
        b.shock_mae,
        b.baseline_mae,
        b.shock_rmse,
        b.baseline_rmse,
        b.smape,
        b.directional_accuracy,
      ].join(",")
    );
    const csv = [headers.join(","), ...rows].join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "econpulse_backtest_benchmarks.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  const sendQuestion = async (q: string) => {
    const trimmed = q.trim();
    if (!trimmed || asking) return;
    const priorHistory = (messagesByAsset[asset.id] ?? []).slice(-6).map((m) => ({
      role: m.role,
      content: m.content,
    }));
    setInput("");
    setAsking(true);
    setMessagesByAsset((prev) => ({
      ...prev,
      [asset.id]: [...(prev[asset.id] ?? []), { role: "user", content: trimmed }],
    }));

    try {
      const res = await api.askAnalyst(asset.id, trimmed, priorHistory);
      setMessagesByAsset((prev) => ({
        ...prev,
        [asset.id]: [
          ...(prev[asset.id] ?? []),
          { role: "assistant", content: res.answer, provider: res.provider },
        ],
      }));
    } finally {
      setAsking(false);
    }
  };

  return (
    <div className="space-y-5">
      {/* Ablation & Walk-Forward Diagnostics for Active Asset */}
      {diagnostics && (
        <div className="grid grid-cols-1 gap-4 sm:gap-5 xl:grid-cols-12">
          <div className="ep-card rounded-lg p-4 sm:p-5 xl:col-span-5">
            <h3 className="text-sm font-semibold text-slate-100">
              3-Model Ablation Study — {asset.name}
            </h3>
            <p className="mt-0.5 text-xs text-slate-400">
              Proving incremental value of news + weather exogenous signals (12W CV)
            </p>

            <div className="mt-4 space-y-2.5 text-xs">
              <div className="ep-well flex items-center justify-between rounded-md px-3 py-2.5">
                <span className="ep-text-secondary">1. Statistical Baseline (EWMA)</span>
                <span className="ep-text-secondary font-mono-num">
                  MAE {diagnostics.ablation.baseline_mae.toFixed(3)} · RMSE{" "}
                  {diagnostics.ablation.baseline_rmse.toFixed(3)}
                </span>
              </div>
              <div className="ep-well flex items-center justify-between rounded-md px-3 py-2.5">
                <span className="ep-text">2. LightGBM (Price-Only)</span>
                <span className="ep-text font-mono-num">
                  MAE {diagnostics.ablation.price_lgb_mae.toFixed(3)} · RMSE{" "}
                  {diagnostics.ablation.price_lgb_rmse.toFixed(3)}
                </span>
              </div>
              <div className="flex items-center justify-between rounded-md border border-sky-500/30 bg-sky-500/10 px-3 py-2.5">
                <span className="font-medium text-sky-300">3. LightGBM (Shock-Augmented)</span>
                <span className="font-mono-num font-semibold text-sky-200">
                  MAE {diagnostics.ablation.shock_lgb_mae.toFixed(3)} · RMSE{" "}
                  {diagnostics.ablation.shock_lgb_rmse.toFixed(3)}
                </span>
              </div>
            </div>

            <div className="mt-4 grid grid-cols-3 gap-2 border-t border-slate-800/80 pt-3 text-center">
              <div>
                <div className="text-[10.5px] uppercase text-slate-500">sMAPE</div>
                <div className="font-mono-num text-sm font-semibold text-slate-200">
                  {diagnostics.ablation.smape.toFixed(2)}%
                </div>
              </div>
              <div>
                <div className="text-[10.5px] uppercase text-slate-500">Dir. Accuracy</div>
                <div className="font-mono-num text-sm font-semibold text-emerald-400">
                  {diagnostics.ablation.directional_accuracy.toFixed(1)}%
                </div>
              </div>
              <div>
                <div className="text-[10.5px] uppercase text-slate-500">80% Coverage</div>
                <div className="font-mono-num text-sm font-semibold text-sky-300">
                  {diagnostics.ablation.interval_coverage_80.toFixed(1)}%
                </div>
              </div>
            </div>
          </div>

          <div className="ep-card rounded-lg p-4 sm:p-5 xl:col-span-7">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="ep-text text-sm font-semibold">
                  Walk-Forward Out-of-Sample Fit (Last 12 Weeks)
                </h3>
                <p className="ep-text-secondary mt-0.5 text-xs">
                  Actual realized weekly close vs. 1-week-ahead out-of-sample predictions
                </p>
              </div>
              <div className="ep-well inline-flex rounded-md p-0.5">
                <button
                  type="button"
                  onClick={() => setDiagMode("fit")}
                  className={`rounded px-2.5 py-1 text-xs font-medium transition-colors ${
                    diagMode === "fit"
                      ? "bg-sky-500/20 text-sky-400"
                      : "ep-text-secondary hover:text-sky-400"
                  }`}
                >
                  Fit
                </button>
                <button
                  type="button"
                  onClick={() => setDiagMode("residuals")}
                  className={`rounded px-2.5 py-1 text-xs font-medium transition-colors ${
                    diagMode === "residuals"
                      ? "bg-sky-500/20 text-sky-400"
                      : "ep-text-secondary hover:text-sky-400"
                  }`}
                >
                  Residuals
                </button>
              </div>
            </div>
            <div className="mt-3 h-[230px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                {diagMode === "fit" ? (
                  <LineChart
                    data={diagnostics.walk_forward}
                    margin={{ top: 8, right: 16, left: 0, bottom: 0 }}
                  >
                    <CartesianGrid stroke="var(--ep-grid)" strokeDasharray="3 3" vertical={false} />
                    <XAxis
                      dataKey="date"
                      tick={{ fill: "var(--ep-text-muted)", fontSize: 10.5 }}
                      axisLine={{ stroke: "var(--ep-grid)" }}
                      tickLine={false}
                    />
                    <YAxis
                      domain={["auto", "auto"]}
                      tick={{ fill: "var(--ep-text-muted)", fontSize: 11 }}
                      axisLine={false}
                      tickLine={false}
                      width={52}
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
                    <Line
                      type="monotone"
                      dataKey="actual"
                      stroke="var(--ep-text)"
                      strokeWidth={2.5}
                      dot={{ r: 3, fill: "var(--ep-text)" }}
                      name="Actual Close"
                    />
                    <Line
                      type="monotone"
                      dataKey="shock_lgb"
                      stroke="#38BDF8"
                      strokeWidth={2}
                      dot={{ r: 3, fill: "#38BDF8" }}
                      name="Shock-LGBM"
                    />
                    <Line
                      type="monotone"
                      dataKey="baseline"
                      stroke="#94A3B8"
                      strokeWidth={1.5}
                      strokeDasharray="4 4"
                      dot={false}
                      name="Baseline"
                    />
                  </LineChart>
                ) : (
                  <BarChart
                    data={diagnostics.walk_forward.map((w) => ({
                      date: w.date,
                      residual: Number((w.actual - w.shock_lgb).toFixed(3)),
                    }))}
                    margin={{ top: 8, right: 16, left: 0, bottom: 0 }}
                  >
                    <CartesianGrid stroke="var(--ep-grid)" strokeDasharray="3 3" vertical={false} />
                    <XAxis
                      dataKey="date"
                      tick={{ fill: "var(--ep-text-muted)", fontSize: 10.5 }}
                      axisLine={{ stroke: "var(--ep-grid)" }}
                      tickLine={false}
                    />
                    <YAxis
                      tick={{ fill: "var(--ep-text-muted)", fontSize: 11 }}
                      axisLine={false}
                      tickLine={false}
                      width={52}
                    />
                    <ReferenceLine y={0} stroke="var(--ep-text-muted)" />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "var(--ep-tooltip-bg)",
                        borderColor: "var(--ep-border-strong)",
                        color: "var(--ep-text)",
                        borderRadius: "8px",
                        fontSize: "12px",
                      }}
                    />
                    <Bar dataKey="residual" name="Residual (Actual - Pred)" radius={[3, 3, 3, 3]}>
                      {diagnostics.walk_forward.map((w, i) => (
                        <Cell
                          key={i}
                          fill={w.actual - w.shock_lgb >= 0 ? "#10B981" : "#F43F5E"}
                        />
                      ))}
                    </Bar>
                  </BarChart>
                )}
              </ResponsiveContainer>
            </div>
            <div className="ep-text-secondary mt-2.5 flex flex-wrap items-center gap-5 border-t pt-2.5 text-[11px]" style={{ borderColor: "var(--ep-border)" }}>
              {diagMode === "fit" ? (
                <>
                  <span className="flex items-center gap-2">
                    <span className="h-0.5 w-4" style={{ backgroundColor: "var(--ep-text)" }} /> Actual Close
                  </span>
                  <span className="flex items-center gap-2">
                    <span className="h-0.5 w-4 bg-sky-400" /> Shock-LGBM
                  </span>
                  <span className="flex items-center gap-2">
                    <span className="h-0.5 w-4 border-t-2 border-dashed border-slate-400" /> Baseline
                  </span>
                </>
              ) : (
                <>
                  <span className="flex items-center gap-2">
                    <span className="h-2.5 w-2.5 rounded-xs bg-emerald-500" /> Positive Residual (Actual &gt; Pred)
                  </span>
                  <span className="flex items-center gap-2">
                    <span className="h-2.5 w-2.5 rounded-xs bg-rose-500" /> Negative Residual (Actual &lt; Pred)
                  </span>
                </>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Cross-Asset Backtest Table */}
      <div className="ep-card rounded-lg p-4 sm:p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-slate-100">
              Cross-Asset Rolling-Origin Backtest Comparison (1W Horizon)
            </h3>
            <p className="mt-0.5 text-xs text-slate-400">
              Walk-forward validation comparing Shock-Adjusted LightGBM against Statistical Baseline
            </p>
          </div>
          <button
            type="button"
            onClick={exportBenchmarksCsv}
            className="ep-btn-secondary inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors"
          >
            <Download className="h-3.5 w-3.5 text-sky-400" />
            <span>Export CSV</span>
          </button>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-[11px] uppercase tracking-wider text-slate-400">
                <th className="py-2 pr-3 font-medium">Instrument</th>
                <th className="py-2 pr-3 font-medium">Category</th>
                <th className="py-2 pr-3 text-right font-medium">Shock-LGBM MAE</th>
                <th className="py-2 pr-3 text-right font-medium">Baseline MAE</th>
                <th className="py-2 pr-3 text-right font-medium">Shock-LGBM RMSE</th>
                <th className="py-2 pr-3 text-right font-medium">Baseline RMSE</th>
                <th className="py-2 pr-3 text-right font-medium">sMAPE</th>
                <th className="py-2 text-right font-medium">Dir. Acc.</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {benchmarks.map((row) => {
                const active = row.asset_id === asset.id;
                const beatsBaseline = row.shock_mae <= row.baseline_mae;
                return (
                  <tr
                    key={row.asset_id}
                    className={active ? "bg-sky-500/10" : "ep-tr"}
                  >
                    <td className="py-2.5 pr-3 font-medium text-slate-100">
                      {row.asset_name}{" "}
                      <span className="font-mono-num text-[11px] text-slate-500">
                        ({row.symbol})
                      </span>
                    </td>
                    <td className="py-2.5 pr-3 text-slate-400">{row.category}</td>
                    <td
                      className={`py-2.5 pr-3 text-right font-mono-num font-semibold ${
                        beatsBaseline ? "text-emerald-400" : "text-slate-200"
                      }`}
                    >
                      {row.shock_mae.toFixed(3)}
                    </td>
                    <td className="py-2.5 pr-3 text-right font-mono-num text-slate-400">
                      {row.baseline_mae.toFixed(3)}
                    </td>
                    <td className="py-2.5 pr-3 text-right font-mono-num text-slate-200">
                      {row.shock_rmse.toFixed(3)}
                    </td>
                    <td className="py-2.5 pr-3 text-right font-mono-num text-slate-400">
                      {row.baseline_rmse.toFixed(3)}
                    </td>
                    <td className="py-2.5 pr-3 text-right font-mono-num text-slate-300">
                      {row.smape.toFixed(2)}%
                    </td>
                    <td className="py-2.5 text-right font-mono-num text-sky-300">
                      {row.directional_accuracy.toFixed(1)}%
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Grounded Analyst Q&A */}
      <div className="ep-card rounded-lg p-4 sm:p-5">
        <div className="mb-3">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
            <Sparkles className="h-4 w-4 text-sky-400" />
            <span>Grounded Analyst Q&amp;A — {asset.name}</span>
          </h3>
          <p className="mt-0.5 text-xs text-slate-400">
            Answers are strictly grounded in stored Postgres metrics, SHAP drivers, and scored news
          </p>
        </div>

        <div className="mb-4 flex flex-wrap gap-2">
          {STARTERS.map((q) => (
            <button
              key={q}
              type="button"
              onClick={() => sendQuestion(q)}
              className="ep-well ep-text-secondary rounded-md px-3 py-1.5 text-xs transition-colors hover:border-sky-500/40 hover:text-sky-500"
            >
              {q}
            </button>
          ))}
        </div>

        <div className="ep-well mb-4 max-h-[300px] space-y-3 overflow-y-auto rounded-md p-4">
          {messages.length === 0 ? (
            <div className="py-6 text-center text-xs text-slate-500">
              Select a starter prompt above or ask a question about {asset.name}.
            </div>
          ) : (
            messages.map((m, idx) => (
              <div
                key={idx}
                className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}
              >
                <div
                  className={`max-w-[85%] rounded-lg px-3.5 py-2.5 text-xs leading-relaxed whitespace-pre-wrap ${
                    m.role === "user" ? "ep-chat-user" : "ep-chat-assistant"
                  }`}
                >
                  {m.content.replace(/\*\*/g, "").replace(/\*/g, "").replace(/`/g, "")}
                  {m.provider && (
                    <div className="mt-1.5 font-mono-num text-[10px] text-slate-500">
                      source: {m.provider}
                    </div>
                  )}
                </div>
              </div>
            ))
          )}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendQuestion(input);
          }}
          className="flex gap-2"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={`Ask about ${asset.name} forecasts, drivers, or news shocks...`}
            aria-label="Ask analyst question"
            className="ep-well ep-text flex-1 rounded-md px-3.5 py-2 text-xs placeholder-slate-500 focus:border-sky-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={asking || !input.trim()}
            className="inline-flex items-center gap-1.5 rounded-md bg-sky-500 px-4 py-2 text-xs font-medium text-slate-950 transition-colors hover:bg-sky-400 disabled:opacity-40"
          >
            <Send className="h-3.5 w-3.5" />
            <span>Ask</span>
          </button>
        </form>
      </div>
    </div>
  );
}
