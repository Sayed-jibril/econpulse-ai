from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

EventType = Literal[
    "supply_disruption",
    "policy_tariff",
    "weather_shock",
    "currency_crisis",
    "demand_surge",
    "macro_neutral",
]


class ExtractedNewsSignal(BaseModel):
    headline_index: int
    event_type: EventType
    direction: float = Field(
        ..., ge=-1.0, le=1.0, description="-1 bearish/price-drop, +1 bullish/price-spike"
    )
    magnitude: float = Field(..., ge=0.0, le=1.0, description="0 negligible, 1 severe global shock")
    confidence: float = Field(..., ge=0.0, le=1.0)
    summary: str = Field(..., min_length=5, max_length=280)


class BatchedNewsExtraction(BaseModel):
    signals: list[ExtractedNewsSignal]


class ForecastMetricsSummary(BaseModel):
    asset_id: str
    asset_name: str
    unit: str
    latest_price: float
    latest_date: str
    horizon_weeks: int
    baseline_p50: float
    shock_p10: float
    shock_p50: float
    shock_p90: float
    delta_pct: float
    decayed_news_shock: float
    weather_anomaly_score: float
    top_drivers: list[dict[str, float | str]]
    backtest_mae: float | None = None
    backtest_rmse: float | None = None
    backtest_smape: float | None = None
    generated_at: datetime
