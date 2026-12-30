from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from econpulse.config import AssetConfig, load_assets
from econpulse.db.models import (
    ExecutiveBrief,
    FeatureAttribution,
    ForecastPoint,
    ForecastRun,
    GdeltDailySignal,
    MarketSeries,
    NewsEvent,
    PipelineRun,
    WeatherObservation,
)
from econpulse.db.session import get_session, init_db
from econpulse.models.features import build_weekly_feature_frame
from econpulse.models.forecaster import ForecastOutput, run_forecast_and_explain
from econpulse.schemas import ForecastMetricsSummary


@st.cache_data(ttl=300)
def load_asset_bundle(asset_id: str) -> dict:
    """Load all persisted series, forecasts, SHAP drivers, news, and briefs for an asset."""
    init_db()
    with get_session() as session:
        mkt = (
            session.query(MarketSeries)
            .filter(MarketSeries.asset_id == asset_id, MarketSeries.source == "yfinance")
            .order_by(MarketSeries.obs_date.asc())
            .all()
        )
        df_mkt = pd.DataFrame(
            [{"date": r.obs_date, "close": r.close, "high": r.high, "low": r.low} for r in mkt]
        )

        fcst_run = (
            session.query(ForecastRun)
            .filter(ForecastRun.asset_id == asset_id)
            .order_by(ForecastRun.run_timestamp.desc())
            .first()
        )
        fcst_points = []
        attributions = []
        if fcst_run:
            pts = (
                session.query(ForecastPoint)
                .filter(ForecastPoint.run_id == fcst_run.id)
                .order_by(ForecastPoint.horizon_week.asc())
                .all()
            )
            fcst_points = [
                {
                    "horizon_week": p.horizon_week,
                    "target_date": p.target_date,
                    "baseline_p50": p.baseline_p50,
                    "shock_p10": p.shock_p10,
                    "shock_p50": p.shock_p50,
                    "shock_p90": p.shock_p90,
                }
                for p in pts
            ]
            attrs = (
                session.query(FeatureAttribution)
                .filter(FeatureAttribution.run_id == fcst_run.id)
                .all()
            )
            attributions = [
                {
                    "feature_name": a.feature_name,
                    "feature_group": a.feature_group,
                    "shap_value": a.shap_value,
                }
                for a in attrs
            ]

        news_rows = (
            session.query(NewsEvent)
            .filter(NewsEvent.asset_id == asset_id)
            .order_by(NewsEvent.published_at.desc())
            .limit(60)
            .all()
        )
        news_list = [
            {
                "title": n.title,
                "source_name": n.source_name,
                "source_url": n.source_url,
                "published_at": n.published_at,
                "event_type": n.event_type,
                "direction": n.direction,
                "magnitude": n.magnitude,
                "confidence": n.confidence,
                "summary": n.summary,
                "provider": n.provider,
            }
            for n in news_rows
        ]

        gdelt_rows = (
            session.query(GdeltDailySignal)
            .filter(GdeltDailySignal.asset_id == asset_id)
            .order_by(GdeltDailySignal.obs_date.asc())
            .all()
        )
        df_gdelt = pd.DataFrame(
            [
                {"date": g.obs_date, "tone": g.avg_tone, "volume": g.article_volume}
                for g in gdelt_rows
            ]
        )

        weather_latest = (
            session.query(WeatherObservation)
            .filter(WeatherObservation.asset_id == asset_id)
            .order_by(WeatherObservation.obs_date.desc())
            .first()
        )

        brief_row = (
            session.query(ExecutiveBrief)
            .filter(ExecutiveBrief.asset_id == asset_id)
            .order_by(ExecutiveBrief.created_at.desc())
            .first()
        )
        brief_md = brief_row.brief_markdown if brief_row else ""
        metrics_obj = (
            ForecastMetricsSummary.model_validate(json.loads(brief_row.metrics_json))
            if brief_row and brief_row.metrics_json
            else None
        )

        run_info = (
            {
                "run_timestamp": fcst_run.run_timestamp,
                "backtest_mae": fcst_run.backtest_mae,
                "backtest_rmse": fcst_run.backtest_rmse,
                "backtest_smape": fcst_run.backtest_smape,
                "baseline_mae": fcst_run.baseline_mae,
                "baseline_rmse": fcst_run.baseline_rmse,
                "directional_accuracy": fcst_run.directional_accuracy,
            }
            if fcst_run
            else None
        )

        return {
            "df_mkt": df_mkt,
            "fcst_points": fcst_points,
            "attributions": attributions,
            "news": news_list,
            "df_gdelt": df_gdelt,
            "weather_temp_anom": weather_latest.temp_anomaly_c if weather_latest else 0.0,
            "weather_precip_anom": weather_latest.precip_anomaly_mm if weather_latest else 0.0,
            "brief_md": brief_md,
            "brief_provider": brief_row.provider if brief_row else "none",
            "metrics": metrics_obj,
            "run_info": run_info,
        }


@st.cache_data(ttl=300)
def load_all_backtest_summary() -> pd.DataFrame:
    """Load latest backtest metrics across all configured assets."""
    init_db()
    assets = load_assets()
    rows = []
    with get_session() as session:
        for asset in assets:
            run = (
                session.query(ForecastRun)
                .filter(ForecastRun.asset_id == asset.id)
                .order_by(ForecastRun.run_timestamp.desc())
                .first()
            )
            if run:
                rows.append(
                    {
                        "Asset": asset.name,
                        "Symbol": asset.symbol,
                        "Category": asset.category,
                        "Shock-LGBM MAE": round(run.backtest_mae or 0.0, 3),
                        "Baseline MAE": round(run.baseline_mae or 0.0, 3),
                        "Shock-LGBM RMSE": round(run.backtest_rmse or 0.0, 3),
                        "Baseline RMSE": round(run.baseline_rmse or 0.0, 3),
                        "sMAPE (%)": round(run.backtest_smape or 0.0, 2),
                        "Directional Acc (%)": round(run.directional_accuracy or 0.0, 1),
                    }
                )
    return pd.DataFrame(rows)


@st.cache_data(ttl=120)
def load_latest_pipeline_run() -> dict | None:
    init_db()
    with get_session() as session:
        pr = session.query(PipelineRun).order_by(PipelineRun.started_at.desc()).first()
        if not pr:
            return None
        return {
            "started_at": pr.started_at,
            "finished_at": pr.finished_at,
            "status": pr.status,
            "rows_ingested": pr.rows_ingested,
            "news_scored": pr.news_scored,
            "llm_provider": pr.llm_provider,
        }


@st.cache_resource(ttl=1800)
def get_simulator_model(asset_id: str) -> ForecastOutput | None:
    """Cache trained LightGBM quantile models per asset for instant what-if simulation."""
    init_db()
    with get_session() as session:
        df_feat = build_weekly_feature_frame(session, asset_id)
        if df_feat.empty:
            return None
        return run_forecast_and_explain(df_feat, horizons=4)


def get_selected_asset() -> AssetConfig:
    assets = load_assets()
    selected_id = st.session_state.get("selected_asset_id", assets[0].id)
    for a in assets:
        if a.id == selected_id:
            return a
    return assets[0]
