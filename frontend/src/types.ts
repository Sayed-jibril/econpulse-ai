export interface AssetSummary {
  id: string;
  symbol: string;
  name: string;
  category: string;
  unit: string;
  region: string;
  latest_price: number | null;
  change_1w_pct: number;
  forecast_4w_p50: number | null;
}

export interface PipelineInfo {
  started_at: string;
  status: string;
  rows_ingested: number;
  news_scored: number;
  llm_provider: string;
}

export interface ForecastPoint {
  horizon_week: number;
  target_date: string;
  baseline_p50: number;
  shock_p10: number;
  shock_p50: number;
  shock_p90: number;
}

export interface ShapAttribution {
  feature_group: string;
  shap_value: number;
}

export interface AssetMetrics {
  asset_id: string;
  asset_name: string;
  unit: string;
  latest_price: number;
  latest_date: string;
  horizon_weeks: number;
  baseline_p50: number;
  shock_p10: number;
  shock_p50: number;
  shock_p90: number;
  delta_pct: number;
  decayed_news_shock: number;
  weather_anomaly_score: number;
  backtest_mae: number | null;
  backtest_rmse: number | null;
  backtest_smape: number | null;
}

export interface OverviewResponse {
  asset: AssetSummary;
  history: {
    date: string;
    close: number;
    ema20?: number;
    bb_upper?: number;
    bb_lower?: number;
  }[];
  forecast_points: ForecastPoint[];
  attributions: ShapAttribution[];
  brief_markdown: string;
  brief_provider: string;
  metrics: AssetMetrics | null;
  weather_temp_anom: number;
}

export interface LiveQuote {
  price: number | null;
  timestamp: string | null;
  change_pct: number | null;
}

export interface SimPoint {
  horizon_week: number;
  target_date: string;
  current_p50: number;
  sim_p10: number;
  sim_p50: number;
  sim_p90: number;
  delta_pct: number;
}

export interface NewsEventItem {
  title: string;
  source_name: string;
  source_url: string;
  published_at: string;
  event_type: string;
  direction: number;
  magnitude: number;
  confidence: number;
  summary: string;
  provider: string;
}

export interface NewsBreakdownItem {
  event_type: string;
  count: number;
  avg_direction: number;
}

export interface NewsResponse {
  events: NewsEventItem[];
  breakdown: NewsBreakdownItem[];
  gdelt: { date: string; tone: number; volume: number }[];
  weather_temp_anom: number;
}

export interface BacktestRow {
  asset_id: string;
  asset_name: string;
  symbol: string;
  category: string;
  unit: string;
  shock_mae: number;
  baseline_mae: number;
  shock_rmse: number;
  baseline_rmse: number;
  smape: number;
  directional_accuracy: number;
}

export interface MacroRiskReturnItem {
  asset_id: string;
  name: string;
  symbol: string;
  category: string;
  region: string;
  latest_price: number;
  ann_volatility_pct: number;
  expected_return_4w_pct: number;
  regime: "Low" | "Normal" | "Elevated";
  temp_anomaly_c: number;
  precip_anomaly_mm: number;
}

export interface MacroResponse {
  correlation_matrix: Record<string, string | number>[];
  risk_return: MacroRiskReturnItem[];
}

export interface DiagnosticsResponse {
  asset_id: string;
  ablation: {
    shock_lgb_mae: number;
    shock_lgb_rmse: number;
    price_lgb_mae: number;
    price_lgb_rmse: number;
    baseline_mae: number;
    baseline_rmse: number;
    smape: number;
    directional_accuracy: number;
    interval_coverage_80: number;
  };
  walk_forward: {
    date: string;
    actual: number;
    shock_lgb: number;
    price_lgb: number;
    baseline: number;
  }[];
}

export type PageTab = "overview" | "simulator" | "macro" | "news" | "backtest";
