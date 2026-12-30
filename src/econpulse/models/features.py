from __future__ import annotations

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from econpulse.db.models import GdeltDailySignal, MarketSeries, NewsEvent, WeatherObservation

FEATURE_COLS = [
    "lag_1w",
    "lag_2w",
    "lag_4w",
    "ret_1w",
    "ret_4w",
    "vol_4w",
    "sin_woy",
    "cos_woy",
    "gdelt_tone",
    "gdelt_log_vol",
    "temp_anomaly",
    "precip_anomaly",
    "decayed_news_shock",
]

FEATURE_GROUP_MAP = {
    "lag_1w": "Price Momentum",
    "lag_2w": "Price Momentum",
    "lag_4w": "Price Momentum",
    "ret_1w": "Price Momentum",
    "ret_4w": "Price Momentum",
    "vol_4w": "Volatility & Seasonality",
    "sin_woy": "Volatility & Seasonality",
    "cos_woy": "Volatility & Seasonality",
    "gdelt_tone": "GDELT Media Tone",
    "gdelt_log_vol": "GDELT Media Tone",
    "temp_anomaly": "Weather Anomalies",
    "precip_anomaly": "Weather Anomalies",
    "decayed_news_shock": "News & Geopolitical Shocks",
}


def compute_exponential_decay(raw_series: pd.Series, decay: float = 0.75) -> pd.Series:
    """Apply exponential decay S_t = raw_t + decay * S_{t-1} so shocks persist smoothly."""
    out = np.zeros(len(raw_series), dtype=float)
    vals = raw_series.fillna(0.0).to_numpy(dtype=float)
    for i, val in enumerate(vals):
        prev = out[i - 1] if i > 0 else 0.0
        out[i] = val + decay * prev
    return pd.Series(out, index=raw_series.index)


def build_weekly_feature_frame(session: Session, asset_id: str) -> pd.DataFrame:
    """Build weekly (W-FRI) feature dataframe aligning prices, GDELT, weather, and scored news."""
    mkt_rows = (
        session.query(MarketSeries)
        .filter(MarketSeries.asset_id == asset_id, MarketSeries.source == "yfinance")
        .order_by(MarketSeries.obs_date.asc())
        .all()
    )
    if not mkt_rows:
        return pd.DataFrame()

    df_mkt = pd.DataFrame(
        [{"ds": pd.Timestamp(r.obs_date), "close": float(r.close)} for r in mkt_rows]
    ).set_index("ds")
    weekly_price = df_mkt["close"].resample("W-FRI").last().dropna()
    if len(weekly_price) < 20:
        return pd.DataFrame()

    df = pd.DataFrame({"ds": weekly_price.index, "y": weekly_price.values}).set_index("ds")

    # GDELT daily tone & volume
    gdelt_rows = (
        session.query(GdeltDailySignal)
        .filter(GdeltDailySignal.asset_id == asset_id)
        .order_by(GdeltDailySignal.obs_date.asc())
        .all()
    )
    if gdelt_rows:
        df_g = pd.DataFrame(
            [
                {
                    "ds": pd.Timestamp(r.obs_date),
                    "gdelt_tone": float(r.avg_tone),
                    "gdelt_vol": float(r.article_volume),
                }
                for r in gdelt_rows
            ]
        ).set_index("ds")
        wg = df_g.resample("W-FRI").mean()
        df["gdelt_tone"] = wg["gdelt_tone"].reindex(df.index).ffill().fillna(0.0)
        df["gdelt_log_vol"] = np.log1p(
            wg["gdelt_vol"].reindex(df.index).ffill().fillna(0.0).clip(lower=0.0)
        )
    else:
        df["gdelt_tone"] = 0.0
        df["gdelt_log_vol"] = 0.0

    # Weather anomalies
    w_rows = (
        session.query(WeatherObservation)
        .filter(WeatherObservation.asset_id == asset_id)
        .order_by(WeatherObservation.obs_date.asc())
        .all()
    )
    if w_rows:
        df_w = pd.DataFrame(
            [
                {
                    "ds": pd.Timestamp(r.obs_date),
                    "temp_anomaly": float(r.temp_anomaly_c),
                    "precip_anomaly": float(r.precip_anomaly_mm),
                }
                for r in w_rows
            ]
        ).set_index("ds")
        ww = df_w.resample("W-FRI").mean()
        df["temp_anomaly"] = ww["temp_anomaly"].reindex(df.index).ffill().fillna(0.0)
        df["precip_anomaly"] = ww["precip_anomaly"].reindex(df.index).ffill().fillna(0.0)
    else:
        df["temp_anomaly"] = 0.0
        df["precip_anomaly"] = 0.0

    # Scored News Events -> exponentially decayed shock
    n_rows = session.query(NewsEvent).filter(NewsEvent.asset_id == asset_id).all()
    if n_rows:
        df_n = pd.DataFrame(
            [
                {
                    "ds": pd.Timestamp(r.published_at.date()),
                    "raw_shock": float(r.direction * r.magnitude * r.confidence),
                }
                for r in n_rows
            ]
        ).set_index("ds")
        wn = df_n["raw_shock"].resample("W-FRI").sum().reindex(df.index).fillna(0.0)
        df["decayed_news_shock"] = compute_exponential_decay(wn, decay=0.75)
    else:
        df["decayed_news_shock"] = 0.0

    # Price & seasonal features
    df["lag_1w"] = df["y"].shift(1)
    df["lag_2w"] = df["y"].shift(2)
    df["lag_4w"] = df["y"].shift(4)
    df["ret_1w"] = df["y"].pct_change(1)
    df["ret_4w"] = df["y"].pct_change(4)
    df["vol_4w"] = df["ret_1w"].rolling(4).std().fillna(0.0)

    woy = df.index.isocalendar().week.astype(float)
    df["sin_woy"] = np.sin(2.0 * np.pi * woy / 52.0)
    df["cos_woy"] = np.cos(2.0 * np.pi * woy / 52.0)

    return df.dropna(subset=["lag_1w", "lag_2w", "lag_4w", "ret_1w", "ret_4w"])
