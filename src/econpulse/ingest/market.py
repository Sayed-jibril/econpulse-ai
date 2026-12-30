from __future__ import annotations

import logging
from datetime import date, timedelta

import pandas as pd
import requests
import yfinance as yf
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from econpulse.config import AssetConfig, get_settings
from econpulse.db.models import MarketSeries

logger = logging.getLogger(__name__)


def fetch_yfinance_history(asset: AssetConfig, period: str = "3y") -> pd.DataFrame:
    """Fetch daily OHLCV history from Yahoo Finance (100% free, no API key)."""
    ticker = yf.Ticker(asset.symbol)
    df = ticker.history(period=period, interval="1d", auto_adjust=True)
    if df.empty:
        logger.warning("yfinance returned empty history for %s (%s)", asset.id, asset.symbol)
        return pd.DataFrame()
    df = df.reset_index()
    date_col = "Date" if "Date" in df.columns else df.columns[0]
    df["obs_date"] = pd.to_datetime(df[date_col]).dt.date
    df = df.rename(
        columns={
            "Open": "open",
            "High": "high",
            "Low": "low",
            "Close": "close",
            "Volume": "volume",
        }
    )
    cols = ["obs_date", "open", "high", "low", "close", "volume"]
    for c in cols:
        if c not in df.columns:
            df[c] = None
    return df[cols].dropna(subset=["close"]).drop_duplicates(subset=["obs_date"])


def fetch_live_quote(asset: AssetConfig) -> dict[str, float | str | None]:
    """Fetch latest ~15-min delayed intraday quote from yfinance."""
    try:
        ticker = yf.Ticker(asset.symbol)
        hist = ticker.history(period="5d", interval="15m")
        if hist.empty:
            hist = ticker.history(period="5d", interval="1d")
        if hist.empty:
            return {"price": None, "timestamp": None, "change_pct": None}
        latest_price = float(hist["Close"].iloc[-1])
        prev_price = float(hist["Close"].iloc[0]) if len(hist) > 1 else latest_price
        change_pct = ((latest_price - prev_price) / prev_price * 100.0) if prev_price else 0.0
        ts = hist.index[-1].isoformat()
        return {
            "price": round(latest_price, 4),
            "timestamp": ts,
            "change_pct": round(change_pct, 2),
        }
    except Exception as exc:
        logger.warning("Live quote fetch failed for %s: %s", asset.id, exc)
        return {"price": None, "timestamp": None, "change_pct": None}


def fetch_fred_series(series_id: str, days_back: int = 1095) -> pd.DataFrame:
    """Fetch daily/weekly macro series from FRED if FRED_API_KEY is configured."""
    settings = get_settings()
    if not settings.fred_api_key:
        return pd.DataFrame()
    start_date = (date.today() - timedelta(days=days_back)).isoformat()
    url = "https://api.stlouisfed.org/fred/series/observations"
    params = {
        "series_id": series_id,
        "api_key": settings.fred_api_key,
        "file_type": "json",
        "observation_start": start_date,
    }
    try:
        resp = requests.get(url, params=params, timeout=15)
        resp.raise_for_status()
        obs = resp.json().get("observations", [])
        rows = []
        for item in obs:
            val = item.get("value")
            if val not in (None, "."):
                rows.append({"obs_date": pd.to_datetime(item["date"]).date(), "close": float(val)})
        return pd.DataFrame(rows)
    except Exception as exc:
        logger.warning("FRED fetch failed for %s: %s", series_id, exc)
        return pd.DataFrame()


def upsert_market_series(
    session: Session, asset_id: str, df: pd.DataFrame, source: str = "yfinance"
) -> int:
    """Upsert market observations idempotently into SQLite or Postgres."""
    if df.empty:
        return 0

    dialect = session.bind.dialect.name if session.bind else "sqlite"
    rows_written = 0

    for rec in df.to_dict(orient="records"):
        payload = {
            "asset_id": asset_id,
            "obs_date": rec["obs_date"],
            "source": source,
            "open": float(rec["open"]) if pd.notna(rec.get("open")) else None,
            "high": float(rec["high"]) if pd.notna(rec.get("high")) else None,
            "low": float(rec["low"]) if pd.notna(rec.get("low")) else None,
            "close": float(rec["close"]),
            "volume": float(rec["volume"]) if pd.notna(rec.get("volume")) else None,
        }
        if dialect == "sqlite":
            stmt = sqlite_insert(MarketSeries).values(**payload)
            stmt = stmt.on_conflict_do_update(
                index_elements=["asset_id", "obs_date", "source"],
                set_={
                    "open": stmt.excluded.open,
                    "high": stmt.excluded.high,
                    "low": stmt.excluded.low,
                    "close": stmt.excluded.close,
                    "volume": stmt.excluded.volume,
                },
            )
            session.execute(stmt)
        else:
            existing = (
                session.query(MarketSeries)
                .filter_by(asset_id=asset_id, obs_date=payload["obs_date"], source=source)
                .one_or_none()
            )
            if existing:
                for k, v in payload.items():
                    setattr(existing, k, v)
            else:
                session.add(MarketSeries(**payload))
        rows_written += 1

    return rows_written
