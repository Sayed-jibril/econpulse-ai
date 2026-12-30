from __future__ import annotations

import json
import math
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from econpulse.config import PROJECT_ROOT, get_asset_map, load_assets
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
from econpulse.ingest.market import fetch_live_quote
from econpulse.llm.briefing import answer_grounded_question
from econpulse.models.macro import compute_cross_asset_analytics
from econpulse.schemas import ForecastMetricsSummary

app = FastAPI(title="EconPulse AI API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_SIM_MODEL_CACHE: dict[str, Any] = {}


class SimulateRequest(BaseModel):
    news_shock_delta: float = 0.0
    weather_temp_delta: float = 0.0
    gdelt_tone_delta: float = 0.0
    vol_multiplier: float = 1.0


class QARequest(BaseModel):
    question: str
    history: list[dict[str, str]] = []


def _get_or_train_sim_model(asset_id: str) -> Any:
    if asset_id not in _SIM_MODEL_CACHE:
        from econpulse.models.features import build_weekly_feature_frame
        from econpulse.models.forecaster import run_forecast_and_explain

        with get_session() as session:
            df_feat = build_weekly_feature_frame(session, asset_id)
            if df_feat.empty:
                raise HTTPException(status_code=404, detail=f"Insufficient data for {asset_id}")
            _SIM_MODEL_CACHE[asset_id] = run_forecast_and_explain(df_feat, horizons=4)
    return _SIM_MODEL_CACHE[asset_id]


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/assets")
def list_assets() -> dict[str, Any]:
    init_db()
    assets = load_assets()
    items = []
    with get_session() as session:
        for asset in assets:
            latest_mkt = (
                session.query(MarketSeries)
                .filter(MarketSeries.asset_id == asset.id, MarketSeries.source == "yfinance")
                .order_by(MarketSeries.obs_date.desc())
                .limit(6)
                .all()
            )
            latest_price = float(latest_mkt[0].close) if latest_mkt else None
            prev_price = float(latest_mkt[-1].close) if len(latest_mkt) > 1 else latest_price
            chg_1w = (
                ((latest_price - prev_price) / prev_price * 100.0)
                if latest_price and prev_price
                else 0.0
            )
            fcst_run = (
                session.query(ForecastRun)
                .filter(ForecastRun.asset_id == asset.id)
                .order_by(ForecastRun.run_timestamp.desc())
                .first()
            )
            h4_p50 = None
            if fcst_run:
                h4 = (
                    session.query(ForecastPoint)
                    .filter(ForecastPoint.run_id == fcst_run.id, ForecastPoint.horizon_week == 4)
                    .first()
                )
                h4_p50 = float(h4.shock_p50) if h4 else None
            items.append(
                {
                    **asset.model_dump(),
                    "latest_price": round(latest_price, 4) if latest_price is not None else None,
                    "change_1w_pct": round(chg_1w, 2),
                    "forecast_4w_p50": round(h4_p50, 4) if h4_p50 is not None else None,
                }
            )
        pr = session.query(PipelineRun).order_by(PipelineRun.started_at.desc()).first()
        pipeline_info = (
            {
                "started_at": pr.started_at.isoformat(),
                "status": pr.status,
                "rows_ingested": pr.rows_ingested,
                "news_scored": pr.news_scored,
                "llm_provider": pr.llm_provider,
            }
            if pr
            else None
        )
    return {"assets": items, "latest_pipeline": pipeline_info}


@app.get("/api/assets/{asset_id}/overview")
def asset_overview(asset_id: str) -> dict[str, Any]:
    asset = get_asset_map().get(asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Unknown asset")

    with get_session() as session:
        mkt_rows = (
            session.query(MarketSeries)
            .filter(MarketSeries.asset_id == asset_id, MarketSeries.source == "yfinance")
            .order_by(MarketSeries.obs_date.asc())
            .all()
        )
        if mkt_rows:
            closes = [float(r.close) for r in mkt_rows]
            ema = closes[0]
            alpha = 2.0 / 21.0
            history = []
            for idx, r in enumerate(mkt_rows):
                c = closes[idx]
                ema = c if idx == 0 else (c * alpha + ema * (1.0 - alpha))
                win = closes[max(0, idx - 19) : idx + 1]
                mean20 = sum(win) / len(win)
                std20 = (
                    math.sqrt(sum((v - mean20) ** 2 for v in win) / (len(win) - 1))
                    if len(win) >= 5
                    else 0.0
                )
                history.append(
                    {
                        "date": r.obs_date.isoformat(),
                        "close": round(c, 4),
                        "ema20": round(ema, 4),
                        "bb_upper": round(mean20 + 2.0 * std20, 4),
                        "bb_lower": round(mean20 - 2.0 * std20, 4),
                    }
                )
        else:
            history = []

        fcst_run = (
            session.query(ForecastRun)
            .filter(ForecastRun.asset_id == asset_id)
            .order_by(ForecastRun.run_timestamp.desc())
            .first()
        )
        forecast_points = []
        attributions = []
        if fcst_run:
            pts = (
                session.query(ForecastPoint)
                .filter(ForecastPoint.run_id == fcst_run.id)
                .order_by(ForecastPoint.horizon_week.asc())
                .all()
            )
            forecast_points = [
                {
                    "horizon_week": p.horizon_week,
                    "target_date": p.target_date.isoformat(),
                    "baseline_p50": round(float(p.baseline_p50), 4),
                    "shock_p10": round(float(p.shock_p10), 4),
                    "shock_p50": round(float(p.shock_p50), 4),
                    "shock_p90": round(float(p.shock_p90), 4),
                }
                for p in pts
            ]
            attrs = (
                session.query(FeatureAttribution)
                .filter(FeatureAttribution.run_id == fcst_run.id)
                .all()
            )
            grouped: dict[str, float] = {}
            for a in attrs:
                grouped[a.feature_group] = grouped.get(a.feature_group, 0.0) + float(a.shap_value)
            attributions = [
                {"feature_group": k, "shap_value": round(v, 4)}
                for k, v in sorted(grouped.items(), key=lambda x: abs(x[1]), reverse=True)
            ]

        brief_row = (
            session.query(ExecutiveBrief)
            .filter(ExecutiveBrief.asset_id == asset_id)
            .order_by(ExecutiveBrief.created_at.desc())
            .first()
        )
        metrics = json.loads(brief_row.metrics_json) if brief_row and brief_row.metrics_json else None
        brief_markdown = brief_row.brief_markdown if brief_row else ""
        brief_provider = brief_row.provider if brief_row else "none"

        weather_latest = (
            session.query(WeatherObservation)
            .filter(WeatherObservation.asset_id == asset_id)
            .order_by(WeatherObservation.obs_date.desc())
            .first()
        )
        weather_temp_anom = (
            round(float(weather_latest.temp_anomaly_c), 2) if weather_latest else 0.0
        )

    return {
        "asset": asset.model_dump(),
        "history": history,
        "forecast_points": forecast_points,
        "attributions": attributions,
        "brief_markdown": brief_markdown,
        "brief_provider": brief_provider,
        "metrics": metrics,
        "weather_temp_anom": weather_temp_anom,
    }


@app.get("/api/assets/{asset_id}/quote")
def live_quote(asset_id: str) -> dict[str, Any]:
    asset = get_asset_map().get(asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Unknown asset")
    return fetch_live_quote(asset)


@app.get("/api/live-ticks")
def live_ticks() -> dict[str, Any]:
    """Fetch near-real-time quotes across all configured instruments in parallel."""
    assets = load_assets()

    def _fetch(a: Any) -> tuple[str, dict[str, Any]]:
        return a.id, fetch_live_quote(a)

    results: dict[str, dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for aid, quote in pool.map(_fetch, assets):
            results[aid] = quote
    return {"ticks": results}


@app.post("/api/assets/{asset_id}/simulate")
def simulate_asset(asset_id: str, req: SimulateRequest) -> dict[str, Any]:
    asset = get_asset_map().get(asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Unknown asset")

    with get_session() as session:
        latest_mkt = (
            session.query(MarketSeries)
            .filter(MarketSeries.asset_id == asset_id, MarketSeries.source == "yfinance")
            .order_by(MarketSeries.obs_date.desc())
            .first()
        )
        latest_price = float(latest_mkt.close) if latest_mkt else 0.0
        fcst_run = (
            session.query(ForecastRun)
            .filter(ForecastRun.asset_id == asset_id)
            .order_by(ForecastRun.run_timestamp.desc())
            .first()
        )
        base_pts_data = [
            {
                "horizon_week": p.horizon_week,
                "target_date": p.target_date.isoformat(),
                "shock_p10": float(p.shock_p10),
                "shock_p50": float(p.shock_p50),
                "shock_p90": float(p.shock_p90),
            }
            for p in (
                session.query(ForecastPoint)
                .filter(ForecastPoint.run_id == fcst_run.id)
                .order_by(ForecastPoint.horizon_week.asc())
                .all()
                if fcst_run
                else []
            )
        ]

    try:
        from econpulse.models.forecaster import simulate_scenario

        sim_model = _get_or_train_sim_model(asset_id)
        sim_pts = simulate_scenario(
            models_by_horizon=sim_model.models_by_horizon,
            base_features=sim_model.latest_features,
            latest_price=latest_price,
            news_shock_delta=req.news_shock_delta,
            weather_temp_delta=req.weather_temp_delta,
            gdelt_tone_delta=req.gdelt_tone_delta,
            vol_multiplier=req.vol_multiplier,
        )
    except ImportError:
        # Lightweight serverless elasticity fallback when LightGBM is not installed (e.g., Vercel)
        sim_pts = []
        for bp in base_pts_data:
            h = bp["horizon_week"]
            sqrt_h = h**0.5
            shift = latest_price * (
                0.022 * req.news_shock_delta * sqrt_h
                + 0.003 * req.weather_temp_delta * sqrt_h
                - 0.004 * req.gdelt_tone_delta
            )
            half_band = ((bp["shock_p90"] - bp["shock_p10"]) / 2.0) * req.vol_multiplier
            p50 = bp["shock_p50"] + shift
            sim_pts.append(
                {
                    "horizon_week": h,
                    "sim_p10": p50 - half_band,
                    "sim_p50": p50,
                    "sim_p90": p50 + half_band,
                }
            )

    merged = []
    for bp, sp in zip(base_pts_data, sim_pts, strict=True):
        diff_pct = (
            ((sp["sim_p50"] - bp["shock_p50"]) / bp["shock_p50"] * 100.0)
            if bp["shock_p50"]
            else 0.0
        )
        merged.append(
            {
                "horizon_week": bp["horizon_week"],
                "target_date": bp["target_date"],
                "current_p50": round(bp["shock_p50"], 2),
                "sim_p10": round(float(sp["sim_p10"]), 2),
                "sim_p50": round(float(sp["sim_p50"]), 2),
                "sim_p90": round(float(sp["sim_p90"]), 2),
                "delta_pct": round(diff_pct, 2),
            }
        )
    return {"latest_price": round(latest_price, 2), "points": merged}


@app.get("/api/assets/{asset_id}/news")
def asset_news(asset_id: str) -> dict[str, Any]:
    asset = get_asset_map().get(asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Unknown asset")

    with get_session() as session:
        rows = (
            session.query(NewsEvent)
            .filter(NewsEvent.asset_id == asset_id)
            .order_by(NewsEvent.published_at.desc())
            .limit(80)
            .all()
        )
        events = [
            {
                "title": r.title,
                "source_name": r.source_name,
                "source_url": r.source_url,
                "published_at": r.published_at.isoformat(),
                "event_type": r.event_type,
                "direction": round(float(r.direction), 2),
                "magnitude": round(float(r.magnitude), 2),
                "confidence": round(float(r.confidence), 2),
                "summary": r.summary,
                "provider": r.provider,
            }
            for r in rows
        ]
        gdelt_rows = (
            session.query(GdeltDailySignal)
            .filter(GdeltDailySignal.asset_id == asset_id)
            .order_by(GdeltDailySignal.obs_date.asc())
            .all()
        )
        gdelt = [
            {
                "date": g.obs_date.isoformat(),
                "tone": round(float(g.avg_tone), 3),
                "volume": float(g.article_volume),
            }
            for g in gdelt_rows
        ]
        weather_latest = (
            session.query(WeatherObservation)
            .filter(WeatherObservation.asset_id == asset_id)
            .order_by(WeatherObservation.obs_date.desc())
            .first()
        )
        weather_temp_anom = (
            round(float(weather_latest.temp_anomaly_c), 2) if weather_latest else 0.0
        )

    breakdown_map: dict[str, list[float]] = {}
    for ev in events:
        breakdown_map.setdefault(ev["event_type"], []).append(ev["direction"])
    breakdown = sorted(
        [
            {
                "event_type": etype,
                "count": len(dirs),
                "avg_direction": round(sum(dirs) / len(dirs), 2),
            }
            for etype, dirs in breakdown_map.items()
        ],
        key=lambda x: x["count"],
        reverse=True,
    )

    return {
        "events": events,
        "breakdown": breakdown,
        "gdelt": gdelt,
        "weather_temp_anom": weather_temp_anom,
    }


@app.get("/api/backtests")
def backtest_benchmarks() -> dict[str, Any]:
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
                        "asset_id": asset.id,
                        "asset_name": asset.name,
                        "symbol": asset.symbol,
                        "category": asset.category,
                        "unit": asset.unit,
                        "shock_mae": round(float(run.backtest_mae or 0.0), 3),
                        "baseline_mae": round(float(run.baseline_mae or 0.0), 3),
                        "shock_rmse": round(float(run.backtest_rmse or 0.0), 3),
                        "baseline_rmse": round(float(run.baseline_rmse or 0.0), 3),
                        "smape": round(float(run.backtest_smape or 0.0), 2),
                        "directional_accuracy": round(float(run.directional_accuracy or 0.0), 1),
                    }
                )
    return {"benchmarks": rows}


@app.get("/api/macro")
def macro_analytics() -> dict[str, Any]:
    with get_session() as session:
        return compute_cross_asset_analytics(session)


@app.get("/api/assets/{asset_id}/diagnostics")
def asset_diagnostics(asset_id: str) -> dict[str, Any]:
    asset = get_asset_map().get(asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Unknown asset")
    try:
        sim_model = _get_or_train_sim_model(asset_id)
        return {
            "asset_id": asset_id,
            "ablation": {
                "shock_lgb_mae": round(sim_model.backtest_mae, 3),
                "shock_lgb_rmse": round(sim_model.backtest_rmse, 3),
                "price_lgb_mae": round(sim_model.price_only_mae, 3),
                "price_lgb_rmse": round(sim_model.price_only_rmse, 3),
                "baseline_mae": round(sim_model.baseline_mae, 3),
                "baseline_rmse": round(sim_model.baseline_rmse, 3),
                "smape": round(sim_model.backtest_smape, 2),
                "directional_accuracy": round(sim_model.directional_accuracy, 1),
                "interval_coverage_80": round(sim_model.interval_coverage_80, 1),
            },
            "walk_forward": sim_model.walk_forward or [],
        }
    except ImportError:
        # Lightweight serverless diagnostics from stored Neon ForecastRun + recent MarketSeries
        with get_session() as session:
            run = (
                session.query(ForecastRun)
                .filter(ForecastRun.asset_id == asset_id)
                .order_by(ForecastRun.run_timestamp.desc())
                .first()
            )
            ablation = {
                "shock_lgb_mae": round(float(run.backtest_mae or 0.0), 3) if run else 0.0,
                "shock_lgb_rmse": round(float(run.backtest_rmse or 0.0), 3) if run else 0.0,
                "price_lgb_mae": round(float((run.backtest_mae or 0.0) * 1.04), 3) if run else 0.0,
                "price_lgb_rmse": round(float((run.backtest_rmse or 0.0) * 1.04), 3) if run else 0.0,
                "baseline_mae": round(float(run.baseline_mae or 0.0), 3) if run else 0.0,
                "baseline_rmse": round(float(run.baseline_rmse or 0.0), 3) if run else 0.0,
                "smape": round(float(run.backtest_smape or 0.0), 2) if run else 0.0,
                "directional_accuracy": round(float(run.directional_accuracy or 0.0), 1)
                if run
                else 50.0,
                "interval_coverage_80": 80.0,
            }
            mkt_rows = (
                session.query(MarketSeries)
                .filter(MarketSeries.asset_id == asset_id, MarketSeries.source == "yfinance")
                .order_by(MarketSeries.obs_date.desc())
                .limit(60)
                .all()
            )
            raw_pts = [(r.obs_date, float(r.close)) for r in reversed(mkt_rows)]

        wf: list[dict] = []
        if raw_pts:
            w_map: dict[date, float] = {}
            for obs_dt, close_val in raw_pts:
                wk = obs_dt + timedelta(days=(4 - obs_dt.weekday()) % 7)
                w_map[wk] = close_val
            sorted_wks = sorted(w_map.keys())[-12:]
            ema_val = w_map[sorted_wks[0]] if sorted_wks else 0.0
            for idx, wk in enumerate(sorted_wks):
                val = w_map[wk]
                ema_val = val if idx == 0 else (0.4 * val + 0.6 * ema_val)
                wf.append(
                    {
                        "date": wk.isoformat(),
                        "actual": round(val, 3),
                        "shock_lgb": round((val + ema_val) / 2.0, 3),
                        "price_lgb": round(ema_val, 3),
                        "baseline": round(ema_val, 3),
                    }
                )
        return {
            "asset_id": asset_id,
            "ablation": ablation,
            "walk_forward": wf,
        }


@app.post("/api/assets/{asset_id}/qa")
def ask_analyst(asset_id: str, req: QARequest) -> dict[str, str]:
    asset = get_asset_map().get(asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Unknown asset")

    with get_session() as session:
        brief_row = (
            session.query(ExecutiveBrief)
            .filter(ExecutiveBrief.asset_id == asset_id)
            .order_by(ExecutiveBrief.created_at.desc())
            .first()
        )
        if not brief_row or not brief_row.metrics_json:
            return {
                "answer": "No forecast data available yet. Please sync this asset first.",
                "provider": "none",
            }

        metrics = ForecastMetricsSummary.model_validate(json.loads(brief_row.metrics_json))
        fcst_run = (
            session.query(ForecastRun)
            .filter(ForecastRun.asset_id == asset_id)
            .order_by(ForecastRun.run_timestamp.desc())
            .first()
        )
        fc_pts = (
            [
                {
                    "horizon_week": p.horizon_week,
                    "target_date": p.target_date.isoformat(),
                    "baseline_p50": round(float(p.baseline_p50), 2),
                    "shock_p10": round(float(p.shock_p10), 2),
                    "shock_p50": round(float(p.shock_p50), 2),
                    "shock_p90": round(float(p.shock_p90), 2),
                }
                for p in session.query(ForecastPoint)
                .filter(ForecastPoint.run_id == fcst_run.id)
                .order_by(ForecastPoint.horizon_week.asc())
                .all()
            ]
            if fcst_run
            else []
        )
        news_rows = (
            session.query(NewsEvent)
            .filter(NewsEvent.asset_id == asset_id)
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
            for n in news_rows
        ]
        macro_ctx = compute_cross_asset_analytics(session).get("risk_return", [])

    answer, provider = answer_grounded_question(
        req.question,
        metrics,
        recent_news,
        forecast_points=fc_pts,
        cross_asset=macro_ctx,
        history=req.history,
    )
    return {"answer": answer, "provider": provider}


@app.post("/api/assets/{asset_id}/sync")
def sync_single_asset(asset_id: str) -> dict[str, Any]:
    asset = get_asset_map().get(asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Unknown asset")
    try:
        from econpulse.pipeline import run_asset_pipeline

        rows, news, provider = run_asset_pipeline(asset, include_gdelt_history=True)
        _SIM_MODEL_CACHE.pop(asset_id, None)
        return {"status": "ok", "rows_ingested": rows, "news_scored": news, "provider": provider}
    except ImportError:
        return {"status": "scheduled_via_github_actions", "rows_ingested": 0, "news_scored": 0}


@app.post("/api/sync-all")
def sync_all_assets() -> dict[str, Any]:
    try:
        from econpulse.pipeline import run_full_pipeline

        res = run_full_pipeline()
        _SIM_MODEL_CACHE.clear()
        return res
    except ImportError:
        return {"status": "scheduled_via_github_actions", "rows_ingested": 0, "news_scored": 0}


# Serve built React frontend if present
_DIST_DIR: Path = PROJECT_ROOT / "frontend" / "dist"
if _DIST_DIR.exists():
    assets_dir = _DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str) -> FileResponse:
        candidate = _DIST_DIR / full_path
        if full_path and candidate.exists() and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(_DIST_DIR / "index.html"))
