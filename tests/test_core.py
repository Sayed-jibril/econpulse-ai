from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from econpulse.ingest.news import deduplicate_headlines, url_hash
from econpulse.llm.extractor import heuristic_score_headline
from econpulse.models.features import FEATURE_COLS, compute_exponential_decay
from econpulse.models.forecaster import run_forecast_and_explain, simulate_scenario


def test_exponential_decay() -> None:
    s = pd.Series([1.0, 0.0, 0.0, 0.0])
    decayed = compute_exponential_decay(s, decay=0.5)
    assert np.allclose(decayed.to_numpy(), [1.0, 0.5, 0.25, 0.125])


def test_deduplicate_headlines() -> None:
    articles = [
        {
            "title": "OPEC cuts crude oil production sharply",
            "url_hash": url_hash("https://a.com/1"),
        },
        {
            "title": "OPEC cuts crude oil production sharply today",
            "url_hash": url_hash("https://b.com/2"),
        },
        {
            "title": "Wheat harvest surges in Black Sea region",
            "url_hash": url_hash("https://c.com/3"),
        },
    ]
    deduped = deduplicate_headlines(articles, threshold=0.65)
    assert len(deduped) == 2


def test_heuristic_scoring() -> None:
    sig = heuristic_score_headline(0, "Severe drought hits Black Sea wheat harvest")
    assert sig.event_type == "weather_shock"
    assert sig.direction > 0
    assert 0.0 <= sig.confidence <= 1.0


def test_forecast_and_scenario_simulator() -> None:
    rng = np.random.default_rng(42)
    n = 70
    dates = pd.date_range(end=date.today(), periods=n, freq="W-FRI")
    prices = 75.0 + np.cumsum(rng.normal(0.0, 1.2, size=n))
    df = pd.DataFrame({"y": prices}, index=dates)
    df["lag_1w"] = df["y"].shift(1)
    df["lag_2w"] = df["y"].shift(2)
    df["lag_4w"] = df["y"].shift(4)
    df["ret_1w"] = df["y"].pct_change(1)
    df["ret_4w"] = df["y"].pct_change(4)
    df["vol_4w"] = df["ret_1w"].rolling(4).std().fillna(0.01)
    woy = df.index.isocalendar().week.astype(float)
    df["sin_woy"] = np.sin(2.0 * np.pi * woy / 52.0)
    df["cos_woy"] = np.cos(2.0 * np.pi * woy / 52.0)
    df["gdelt_tone"] = rng.normal(0.0, 1.0, size=n)
    df["gdelt_log_vol"] = rng.uniform(1.0, 4.0, size=n)
    df["temp_anomaly"] = rng.normal(0.0, 1.5, size=n)
    df["precip_anomaly"] = rng.normal(0.0, 2.0, size=n)
    df["decayed_news_shock"] = rng.normal(0.0, 0.3, size=n)
    df = df.dropna()

    out = run_forecast_and_explain(df, horizons=4)
    assert len(out.points) == 4
    for pt in out.points:
        assert pt["shock_p10"] <= pt["shock_p50"] <= pt["shock_p90"]
    assert len(out.attributions) == len(FEATURE_COLS)

    sim = simulate_scenario(
        models_by_horizon=out.models_by_horizon,
        base_features=out.latest_features,
        latest_price=float(df["y"].iloc[-1]),
        news_shock_delta=0.8,
        weather_temp_delta=3.0,
    )
    assert len(sim) == 4
    assert sim[0]["sim_p10"] <= sim[0]["sim_p50"] <= sim[0]["sim_p90"]
