from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from econpulse.config import load_assets
from econpulse.db.models import ForecastPoint, ForecastRun, MarketSeries, WeatherObservation


def compute_cross_asset_analytics(session: Session) -> dict[str, Any]:
    """Compute cross-asset weekly return correlation matrix, volatility regimes, and risk-return frontier."""
    assets = load_assets()
    weekly_closes: dict[str, pd.Series] = {}
    risk_return: list[dict[str, Any]] = []

    for asset in assets:
        rows = (
            session.query(MarketSeries)
            .filter(MarketSeries.asset_id == asset.id, MarketSeries.source == "yfinance")
            .order_by(MarketSeries.obs_date.asc())
            .all()
        )
        if not rows:
            continue
        df_m = pd.DataFrame(
            [{"ds": pd.Timestamp(r.obs_date), "close": float(r.close)} for r in rows]
        ).set_index("ds")
        w_close = df_m["close"].resample("W-FRI").last().dropna()
        if len(w_close) < 10:
            continue
        weekly_closes[asset.id] = w_close

        log_rets = np.log(w_close / w_close.shift(1)).dropna()
        ann_vol = float(log_rets.tail(12).std() * np.sqrt(52.0) * 100.0) if len(log_rets) >= 4 else 0.0
        full_vol = float(log_rets.std() * np.sqrt(52.0) * 100.0) if len(log_rets) >= 4 else ann_vol
        regime = "Elevated" if ann_vol > full_vol * 1.15 else ("Low" if ann_vol < full_vol * 0.85 else "Normal")

        latest_price = float(w_close.iloc[-1])
        fcst_run = (
            session.query(ForecastRun)
            .filter(ForecastRun.asset_id == asset.id)
            .order_by(ForecastRun.run_timestamp.desc())
            .first()
        )
        expected_ret_4w = 0.0
        if fcst_run:
            h4 = (
                session.query(ForecastPoint)
                .filter(ForecastPoint.run_id == fcst_run.id, ForecastPoint.horizon_week == 4)
                .first()
            )
            if h4 and latest_price:
                expected_ret_4w = (float(h4.shock_p50) - latest_price) / latest_price * 100.0

        w_obs = (
            session.query(WeatherObservation)
            .filter(WeatherObservation.asset_id == asset.id)
            .order_by(WeatherObservation.obs_date.desc())
            .first()
        )

        risk_return.append(
            {
                "asset_id": asset.id,
                "name": asset.name,
                "symbol": asset.symbol,
                "category": asset.category,
                "region": asset.region,
                "latest_price": round(latest_price, 2),
                "ann_volatility_pct": round(ann_vol, 2),
                "expected_return_4w_pct": round(expected_ret_4w, 2),
                "regime": regime,
                "temp_anomaly_c": round(float(w_obs.temp_anomaly_c), 2) if w_obs else 0.0,
                "precip_anomaly_mm": round(float(w_obs.precip_anomaly_mm), 2) if w_obs else 0.0,
            }
        )

    correlation_matrix: list[dict[str, Any]] = []
    if len(weekly_closes) >= 2:
        df_all = pd.DataFrame(weekly_closes).dropna()
        ret_df = np.log(df_all / df_all.shift(1)).dropna()
        corr = ret_df.corr()
        name_map = {a.id: a.symbol for a in assets}
        for row_id in corr.index:
            row_dict: dict[str, Any] = {"asset_id": row_id, "symbol": name_map.get(row_id, row_id)}
            for col_id in corr.columns:
                row_dict[name_map.get(col_id, col_id)] = round(float(corr.loc[row_id, col_id]), 3)
            correlation_matrix.append(row_dict)

    return {
        "correlation_matrix": correlation_matrix,
        "risk_return": risk_return,
    }
