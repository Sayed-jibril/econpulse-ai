from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime

from econpulse.config import AssetConfig, load_assets
from econpulse.db.models import (
    ExecutiveBrief,
    FeatureAttribution,
    ForecastPoint,
    ForecastRun,
    NewsEvent,
    PipelineRun,
)
from econpulse.db.session import get_session, init_db
from econpulse.ingest.market import fetch_fred_series, fetch_yfinance_history, upsert_market_series
from econpulse.ingest.news import fetch_gdelt_timeline, fetch_rss_headlines, upsert_gdelt_signals
from econpulse.ingest.weather import fetch_open_meteo_anomalies, upsert_weather_observations
from econpulse.llm.briefing import generate_executive_brief
from econpulse.llm.extractor import score_and_store_headlines
from econpulse.models.features import build_weekly_feature_frame
from econpulse.models.forecaster import run_forecast_and_explain
from econpulse.schemas import ForecastMetricsSummary

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)


def run_asset_pipeline(
    asset: AssetConfig, include_gdelt_history: bool = True
) -> tuple[int, int, str]:
    """Run full ingestion, news scoring, forecasting, and briefing for one asset."""
    rows_ingested = 0
    news_scored = 0
    llm_provider = "none"

    with get_session() as session:
        # 1. Market prices
        df_mkt = fetch_yfinance_history(asset, period="3y")
        rows_ingested += upsert_market_series(session, asset.id, df_mkt, source="yfinance")

        if asset.fred_series:
            df_fred = fetch_fred_series(asset.fred_series, days_back=1095)
            rows_ingested += upsert_market_series(session, asset.id, df_fred, source="fred")

        # 2. Weather anomalies
        df_weather = fetch_open_meteo_anomalies(asset, days_back=365)
        rows_ingested += upsert_weather_observations(session, asset.id, df_weather)

        # 3. GDELT historical signal
        if include_gdelt_history:
            df_gdelt = fetch_gdelt_timeline(asset, timespan="1y")
            rows_ingested += upsert_gdelt_signals(session, asset.id, df_gdelt)

        # 4. Live RSS + GDELT headlines -> batched LLM / heuristic scoring
        articles = fetch_rss_headlines(asset, max_items=20)
        scored_count, provider_used = score_and_store_headlines(session, asset, articles)
        news_scored += scored_count
        if provider_used not in ("none", "cached"):
            llm_provider = provider_used

        session.flush()

        # 5. Feature engineering & Forecasting
        df_feat = build_weekly_feature_frame(session, asset.id)
        if df_feat.empty:
            logger.warning("Insufficient weekly data for %s; skipping forecast.", asset.id)
            return rows_ingested, news_scored, llm_provider

        fcst = run_forecast_and_explain(df_feat, horizons=4)
        run_ts = datetime.utcnow()
        fcst_run = ForecastRun(
            asset_id=asset.id,
            run_timestamp=run_ts,
            model_name="LightGBM-Quantile + StatsForecast",
            backtest_mae=fcst.backtest_mae,
            backtest_rmse=fcst.backtest_rmse,
            backtest_smape=fcst.backtest_smape,
            baseline_mae=fcst.baseline_mae,
            baseline_rmse=fcst.baseline_rmse,
            directional_accuracy=fcst.directional_accuracy,
        )
        session.add(fcst_run)
        session.flush()

        for pt in fcst.points:
            session.add(ForecastPoint(run_id=fcst_run.id, asset_id=asset.id, **pt))

        for attr in fcst.attributions:
            session.add(FeatureAttribution(run_id=fcst_run.id, asset_id=asset.id, **attr))

        # 6. Grounded Executive Brief
        latest_price = float(df_feat["y"].iloc[-1])
        latest_date = df_feat.index[-1].date().isoformat()
        h4 = fcst.points[-1]
        delta_pct = (
            ((h4["shock_p50"] - latest_price) / latest_price * 100.0) if latest_price else 0.0
        )

        grouped_shap: dict[str, float] = {}
        for attr in fcst.attributions:
            grp = attr["feature_group"]
            grouped_shap[grp] = grouped_shap.get(grp, 0.0) + float(attr["shap_value"])
        top_drivers = [
            {"feature_group": k, "shap_value": round(v, 4)}
            for k, v in sorted(grouped_shap.items(), key=lambda x: abs(x[1]), reverse=True)
        ]

        recent_news_rows = (
            session.query(NewsEvent)
            .filter(NewsEvent.asset_id == asset.id)
            .order_by(NewsEvent.published_at.desc())
            .limit(8)
            .all()
        )
        recent_news = [
            {
                "event_type": n.event_type,
                "direction": n.direction,
                "magnitude": n.magnitude,
                "confidence": n.confidence,
                "summary": n.summary,
                "title": n.title,
            }
            for n in recent_news_rows
        ]

        summary_obj = ForecastMetricsSummary(
            asset_id=asset.id,
            asset_name=asset.name,
            unit=asset.unit,
            latest_price=round(latest_price, 4),
            latest_date=latest_date,
            horizon_weeks=4,
            baseline_p50=round(h4["baseline_p50"], 4),
            shock_p10=round(h4["shock_p10"], 4),
            shock_p50=round(h4["shock_p50"], 4),
            shock_p90=round(h4["shock_p90"], 4),
            delta_pct=round(delta_pct, 2),
            decayed_news_shock=round(float(df_feat["decayed_news_shock"].iloc[-1]), 4),
            weather_anomaly_score=round(float(df_feat["temp_anomaly"].iloc[-1]), 3),
            top_drivers=top_drivers,
            backtest_mae=round(fcst.backtest_mae, 4),
            backtest_rmse=round(fcst.backtest_rmse, 4),
            backtest_smape=round(fcst.backtest_smape, 2),
            generated_at=run_ts,
        )
        brief_md, brief_provider = generate_executive_brief(summary_obj, recent_news)
        session.add(
            ExecutiveBrief(
                asset_id=asset.id,
                created_at=run_ts,
                provider=brief_provider,
                brief_markdown=brief_md,
                metrics_json=json.dumps(summary_obj.model_dump(mode="json")),
            )
        )

    return rows_ingested, news_scored, llm_provider


def run_full_pipeline(asset_ids: list[str] | None = None) -> dict[str, int | str]:
    """Run the complete pipeline across all configured assets and record observability metrics."""
    init_db()
    assets = load_assets()
    if asset_ids:
        assets = [a for a in assets if a.id in asset_ids]

    started = datetime.utcnow()
    total_rows = 0
    total_news = 0
    providers_used: set[str] = set()
    errors: list[str] = []

    for asset in assets:
        logger.info("Running pipeline for %s (%s)...", asset.name, asset.symbol)
        try:
            r, n, p = run_asset_pipeline(asset)
            total_rows += r
            total_news += n
            if p != "none":
                providers_used.add(p)
        except Exception as exc:
            logger.exception("Pipeline error for %s: %s", asset.id, exc)
            errors.append(f"{asset.id}: {exc}")

    with get_session() as session:
        session.add(
            PipelineRun(
                started_at=started,
                finished_at=datetime.utcnow(),
                status="partial_error" if errors else "success",
                rows_ingested=total_rows,
                news_scored=total_news,
                llm_provider=", ".join(sorted(providers_used)) or "heuristic",
                error_message="\n".join(errors) if errors else None,
            )
        )

    return {
        "status": "partial_error" if errors else "success",
        "rows_ingested": total_rows,
        "news_scored": total_news,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run EconPulse AI ingestion & forecasting pipeline."
    )
    parser.add_argument("--assets", nargs="*", help="Optional list of asset IDs to run.")
    args = parser.parse_args()
    result = run_full_pipeline(args.assets)
    logger.info("Pipeline completed: %s", result)


if __name__ == "__main__":
    main()
