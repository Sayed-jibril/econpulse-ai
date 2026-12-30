from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Any

from sqlalchemy.orm import Session

from econpulse.config import load_assets
from econpulse.db.models import ForecastPoint, ForecastRun, MarketSeries, WeatherObservation


def _week_friday(d: date) -> date:
    """Snap a date to its week-ending Friday (matching W-FRI resampling)."""
    offset = (4 - d.weekday()) % 7
    return d + timedelta(days=offset)


def _pearson(xs: list[float], ys: list[float]) -> float:
    n = len(xs)
    if n < 3:
        return 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True))
    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    dy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if dx == 0.0 or dy == 0.0:
        return 0.0
    return num / (dx * dy)


def _stdev(vals: list[float]) -> float:
    if len(vals) < 2:
        return 0.0
    m = sum(vals) / len(vals)
    return math.sqrt(sum((v - m) ** 2 for v in vals) / (len(vals) - 1))


def compute_cross_asset_analytics(session: Session) -> dict[str, Any]:
    """Compute cross-asset weekly return correlation matrix, volatility regimes, and risk-return frontier."""
    assets = load_assets()
    weekly_closes_by_asset: dict[str, dict[date, float]] = {}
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
        w_map: dict[date, float] = {}
        for r in rows:
            w_map[_week_friday(r.obs_date)] = float(r.close)
        if len(w_map) < 10:
            continue
        weekly_closes_by_asset[asset.id] = w_map

        sorted_weeks = sorted(w_map.keys())
        closes = [w_map[w] for w in sorted_weeks]
        log_rets = [
            math.log(closes[i] / closes[i - 1])
            for i in range(1, len(closes))
            if closes[i - 1] > 0 and closes[i] > 0
        ]
        ann_vol = _stdev(log_rets[-12:]) * math.sqrt(52.0) * 100.0 if len(log_rets) >= 4 else 0.0
        full_vol = _stdev(log_rets) * math.sqrt(52.0) * 100.0 if len(log_rets) >= 4 else ann_vol
        regime = (
            "Elevated"
            if ann_vol > full_vol * 1.15
            else ("Low" if ann_vol < full_vol * 0.85 else "Normal")
        )

        latest_price = closes[-1]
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
    asset_ids = list(weekly_closes_by_asset.keys())
    if len(asset_ids) >= 2:
        common_weeks = sorted(
            set.intersection(*(set(weekly_closes_by_asset[aid].keys()) for aid in asset_ids))
        )
        rets_by_asset: dict[str, list[float]] = {aid: [] for aid in asset_ids}
        for i in range(1, len(common_weeks)):
            w_prev, w_curr = common_weeks[i - 1], common_weeks[i]
            for aid in asset_ids:
                p0 = weekly_closes_by_asset[aid][w_prev]
                p1 = weekly_closes_by_asset[aid][w_curr]
                rets_by_asset[aid].append(math.log(p1 / p0) if p0 > 0 and p1 > 0 else 0.0)

        name_map = {a.id: a.symbol for a in assets}
        for row_id in asset_ids:
            row_dict: dict[str, Any] = {"asset_id": row_id, "symbol": name_map.get(row_id, row_id)}
            for col_id in asset_ids:
                c = 1.0 if row_id == col_id else _pearson(rets_by_asset[row_id], rets_by_asset[col_id])
                row_dict[name_map.get(col_id, col_id)] = round(c, 3)
            correlation_matrix.append(row_dict)

    return {
        "correlation_matrix": correlation_matrix,
        "risk_return": risk_return,
    }
