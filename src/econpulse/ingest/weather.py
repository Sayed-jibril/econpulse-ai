from __future__ import annotations

import logging
from datetime import date, timedelta

import pandas as pd
import requests
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from econpulse.config import AssetConfig
from econpulse.db.models import WeatherObservation

logger = logging.getLogger(__name__)


def fetch_open_meteo_anomalies(asset: AssetConfig, days_back: int = 365) -> pd.DataFrame:
    """Fetch daily temperature & precipitation from Open-Meteo (free, no key) and compute 30d anomalies."""
    end_dt = date.today() - timedelta(days=1)
    start_dt = end_dt - timedelta(days=days_back)

    archive_url = "https://archive-api.open-meteo.com/v1/archive"
    params = {
        "latitude": asset.lat,
        "longitude": asset.lon,
        "start_date": start_dt.isoformat(),
        "end_date": end_dt.isoformat(),
        "daily": "temperature_2m_mean,precipitation_sum",
        "timezone": "UTC",
    }
    try:
        resp = requests.get(archive_url, params=params, timeout=20)
        resp.raise_for_status()
        daily = resp.json().get("daily", {})
        dates = daily.get("time", [])
        temps = daily.get("temperature_2m_mean", [])
        precips = daily.get("precipitation_sum", [])
        if not dates:
            return pd.DataFrame()
        df = pd.DataFrame(
            {
                "obs_date": pd.to_datetime(dates).date,
                "temp_mean_c": pd.to_numeric(temps, errors="coerce"),
                "precip_mm": pd.to_numeric(precips, errors="coerce"),
            }
        )
        df["temp_roll_30"] = (
            df["temp_mean_c"].rolling(30, min_periods=7).mean().fillna(df["temp_mean_c"])
        )
        df["precip_roll_30"] = (
            df["precip_mm"].rolling(30, min_periods=7).mean().fillna(df["precip_mm"])
        )
        df["temp_anomaly_c"] = (df["temp_mean_c"] - df["temp_roll_30"]).fillna(0.0)
        df["precip_anomaly_mm"] = (df["precip_mm"] - df["precip_roll_30"]).fillna(0.0)
        return df[["obs_date", "temp_mean_c", "precip_mm", "temp_anomaly_c", "precip_anomaly_mm"]]
    except Exception as exc:
        logger.warning("Open-Meteo fetch failed for %s: %s", asset.id, exc)
        return pd.DataFrame()


def upsert_weather_observations(session: Session, asset_id: str, df: pd.DataFrame) -> int:
    if df.empty:
        return 0
    dialect = session.bind.dialect.name if session.bind else "sqlite"
    rows_written = 0
    for rec in df.to_dict(orient="records"):
        payload = {
            "asset_id": asset_id,
            "obs_date": rec["obs_date"],
            "temp_mean_c": float(rec["temp_mean_c"]) if pd.notna(rec["temp_mean_c"]) else None,
            "precip_mm": float(rec["precip_mm"]) if pd.notna(rec["precip_mm"]) else None,
            "temp_anomaly_c": float(rec["temp_anomaly_c"]),
            "precip_anomaly_mm": float(rec["precip_anomaly_mm"]),
        }
        if dialect == "sqlite":
            stmt = sqlite_insert(WeatherObservation).values(**payload)
            stmt = stmt.on_conflict_do_update(
                index_elements=["asset_id", "obs_date"],
                set_={
                    "temp_mean_c": stmt.excluded.temp_mean_c,
                    "precip_mm": stmt.excluded.precip_mm,
                    "temp_anomaly_c": stmt.excluded.temp_anomaly_c,
                    "precip_anomaly_mm": stmt.excluded.precip_anomaly_mm,
                },
            )
            session.execute(stmt)
        else:
            existing = (
                session.query(WeatherObservation)
                .filter_by(asset_id=asset_id, obs_date=payload["obs_date"])
                .one_or_none()
            )
            if existing:
                for k, v in payload.items():
                    setattr(existing, k, v)
            else:
                session.add(WeatherObservation(**payload))
        rows_written += 1
    return rows_written
