import type {
  AssetSummary,
  BacktestRow,
  DiagnosticsResponse,
  LiveQuote,
  MacroResponse,
  NewsResponse,
  OverviewResponse,
  PipelineInfo,
  SimPoint,
} from "./types";

async function reqJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getAssets: () =>
    reqJson<{ assets: AssetSummary[]; latest_pipeline: PipelineInfo | null }>("/api/assets"),
  getOverview: (assetId: string) =>
    reqJson<OverviewResponse>(`/api/assets/${assetId}/overview`),
  getLiveQuote: (assetId: string) =>
    reqJson<LiveQuote>(`/api/assets/${assetId}/quote`),
  getLiveTicks: () =>
    reqJson<{ ticks: Record<string, LiveQuote> }>("/api/live-ticks"),
  simulate: (
    assetId: string,
    payload: {
      news_shock_delta: number;
      weather_temp_delta: number;
      gdelt_tone_delta: number;
      vol_multiplier: number;
    }
  ) =>
    reqJson<{ latest_price: number; points: SimPoint[] }>(
      `/api/assets/${assetId}/simulate`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }
    ),
  getNews: (assetId: string) =>
    reqJson<NewsResponse>(`/api/assets/${assetId}/news`),
  getBacktests: () =>
    reqJson<{ benchmarks: BacktestRow[] }>("/api/backtests"),
  getMacro: () =>
    reqJson<MacroResponse>("/api/macro"),
  getDiagnostics: (assetId: string) =>
    reqJson<DiagnosticsResponse>(`/api/assets/${assetId}/diagnostics`),
  askAnalyst: (
    assetId: string,
    question: string,
    history: { role: string; content: string }[] = []
  ) =>
    reqJson<{ answer: string; provider: string }>(`/api/assets/${assetId}/qa`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, history }),
    }),
  syncAsset: (assetId: string) =>
    reqJson<{ status: string; rows_ingested: number; news_scored: number }>(
      `/api/assets/${assetId}/sync`,
      { method: "POST" }
    ),
  syncAll: () =>
    reqJson<{ status: string; rows_ingested: number; news_scored: number }>(
      "/api/sync-all",
      { method: "POST" }
    ),
};
