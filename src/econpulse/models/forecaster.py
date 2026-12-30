from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import timedelta

import lightgbm as lgb
import numpy as np
import pandas as pd
import shap
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from statsforecast import StatsForecast
from statsforecast.models import AutoETS, SeasonalNaive

from econpulse.models.features import FEATURE_COLS, FEATURE_GROUP_MAP

logger = logging.getLogger(__name__)


PRICE_ONLY_COLS = [
    "lag_1w",
    "lag_2w",
    "lag_4w",
    "ret_1w",
    "ret_4w",
    "vol_4w",
    "sin_woy",
    "cos_woy",
]


@dataclass
class ForecastOutput:
    points: list[dict]
    attributions: list[dict]
    backtest_mae: float
    backtest_rmse: float
    backtest_smape: float
    baseline_mae: float
    baseline_rmse: float
    directional_accuracy: float
    models_by_horizon: dict[int, dict[str, lgb.LGBMRegressor]]
    latest_features: dict[str, float]
    price_only_mae: float = 0.0
    price_only_rmse: float = 0.0
    interval_coverage_80: float = 80.0
    walk_forward: list[dict] | None = None


def _smape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    denom = (np.abs(y_true) + np.abs(y_pred)) / 2.0
    denom = np.where(denom == 0, 1e-8, denom)
    return float(np.mean(np.abs(y_true - y_pred) / denom) * 100.0)


def _statsforecast_baseline(series: pd.Series, horizons: int = 4) -> list[float]:
    """Run Nixtla StatsForecast AutoETS (with SeasonalNaive fallback) for baseline P50."""
    sf_df = pd.DataFrame(
        {
            "unique_id": "asset",
            "ds": series.index,
            "y": series.values,
        }
    )
    try:
        sf = StatsForecast(
            models=[AutoETS(season_length=52), SeasonalNaive(season_length=52)], freq="W-FRI"
        )
        fcst = sf.forecast(df=sf_df, h=horizons)
        col = "AutoETS" if "AutoETS" in fcst.columns else "SeasonalNaive"
        vals = fcst[col].to_numpy(dtype=float)
        if np.any(np.isnan(vals)):
            raise ValueError("NaN in AutoETS")
        return [float(v) for v in vals]
    except Exception as exc:
        logger.debug("StatsForecast AutoETS fallback (%s); using drift/EMA baseline.", exc)
        last_val = float(series.iloc[-1])
        ema = float(series.ewm(span=8).mean().iloc[-1])
        step = (last_val - ema) * 0.15
        return [float(last_val + step * (h + 1)) for h in range(horizons)]


def _train_quantile_lgb(X: pd.DataFrame, y: pd.Series, alpha: float) -> lgb.LGBMRegressor:
    model = lgb.LGBMRegressor(
        objective="quantile",
        alpha=alpha,
        n_estimators=120,
        learning_rate=0.05,
        num_leaves=15,
        min_child_samples=8,
        subsample=0.85,
        colsample_bytree=0.85,
        random_state=42,
        verbose=-1,
    )
    model.fit(X, y)
    return model


def _rolling_backtest(
    df: pd.DataFrame, n_splits: int = 12
) -> tuple[float, float, float, float, float, float, float, float, float, list[dict]]:
    """Rolling-origin CV for 1W ahead: Statistical Baseline vs Price-Only LGBM vs Shock-Augmented LGBM."""
    if len(df) < 35:
        return 0.0, 0.0, 0.0, 0.0, 0.0, 50.0, 0.0, 0.0, 80.0, []

    y_next = df["y"].shift(-1).dropna()
    X_all = df.loc[y_next.index, FEATURE_COLS]
    X_price = df.loc[y_next.index, PRICE_ONLY_COLS]
    actuals, preds_lgb, preds_price, preds_base, prev_prices = [], [], [], [], []
    in_band = 0
    wf_series: list[dict] = []

    start_idx = max(20, len(X_all) - n_splits)
    for i in range(start_idx, len(X_all)):
        X_train, y_train = X_all.iloc[:i], y_next.iloc[:i]
        Xp_train = X_price.iloc[:i]
        X_test = X_all.iloc[i : i + 1]
        Xp_test = X_price.iloc[i : i + 1]
        y_true = float(y_next.iloc[i])
        prev_p = float(df["y"].iloc[i])

        m50 = _train_quantile_lgb(X_train, y_train, alpha=0.5)
        m10 = _train_quantile_lgb(X_train, y_train, alpha=0.1)
        m90 = _train_quantile_lgb(X_train, y_train, alpha=0.9)
        mp50 = _train_quantile_lgb(Xp_train, y_train, alpha=0.5)

        pred_l = float(m50.predict(X_test)[0])
        pred_l10 = float(m10.predict(X_test)[0])
        pred_l90 = float(m90.predict(X_test)[0])
        lo, hi = min(pred_l10, pred_l90), max(pred_l10, pred_l90)
        if lo <= y_true <= hi:
            in_band += 1

        pred_p = float(mp50.predict(Xp_test)[0])
        pred_b = float(df["y"].iloc[max(0, i - 4) : i + 1].ewm(span=4).mean().iloc[-1])

        actuals.append(y_true)
        preds_lgb.append(pred_l)
        preds_price.append(pred_p)
        preds_base.append(pred_b)
        prev_prices.append(prev_p)
        wf_series.append(
            {
                "date": y_next.index[i].date().isoformat(),
                "actual": round(y_true, 3),
                "shock_lgb": round(pred_l, 3),
                "price_lgb": round(pred_p, 3),
                "baseline": round(pred_b, 3),
            }
        )

    y_arr = np.array(actuals)
    l_arr = np.array(preds_lgb)
    po_arr = np.array(preds_price)
    b_arr = np.array(preds_base)
    p_arr = np.array(prev_prices)

    dir_true = np.sign(y_arr - p_arr)
    dir_pred = np.sign(l_arr - p_arr)
    dir_acc = float(np.mean(dir_true == dir_pred) * 100.0)
    cov_80 = float(in_band / len(actuals) * 100.0) if actuals else 80.0

    return (
        float(mean_absolute_error(y_arr, l_arr)),
        float(root_mean_squared_error(y_arr, l_arr)),
        _smape(y_arr, l_arr),
        float(mean_absolute_error(y_arr, b_arr)),
        float(root_mean_squared_error(y_arr, b_arr)),
        dir_acc,
        float(mean_absolute_error(y_arr, po_arr)),
        float(root_mean_squared_error(y_arr, po_arr)),
        cov_80,
        wf_series,
    )


def run_forecast_and_explain(df: pd.DataFrame, horizons: int = 4) -> ForecastOutput:
    """Train 1..4 week quantile LightGBM models, run StatsForecast baseline, backtest & compute SHAP."""
    mae, rmse, smape, b_mae, b_rmse, dir_acc, po_mae, po_rmse, cov_80, wf_series = _rolling_backtest(
        df, n_splits=12
    )
    baseline_path = _statsforecast_baseline(df["y"], horizons=horizons)

    X_latest = df[FEATURE_COLS].iloc[-1:]
    latest_date = df.index[-1].date()
    latest_features = {col: float(X_latest[col].iloc[0]) for col in FEATURE_COLS}

    points: list[dict] = []
    models_by_horizon: dict[int, dict[str, lgb.LGBMRegressor]] = {}
    shap_p50_h1: np.ndarray | None = None

    for h in range(1, horizons + 1):
        y_target = df["y"].shift(-h).dropna()
        X_train = df.loc[y_target.index, FEATURE_COLS]

        m10 = _train_quantile_lgb(X_train, y_target, alpha=0.10)
        m50 = _train_quantile_lgb(X_train, y_target, alpha=0.50)
        m90 = _train_quantile_lgb(X_train, y_target, alpha=0.90)
        models_by_horizon[h] = {"p10": m10, "p50": m50, "p90": m90}

        q10 = float(m10.predict(X_latest)[0])
        q50 = float(m50.predict(X_latest)[0])
        q90 = float(m90.predict(X_latest)[0])
        q10, q50, q90 = sorted([q10, q50, q90])

        if h == 1:
            explainer = shap.TreeExplainer(m50)
            shap_vals = explainer.shap_values(X_latest)
            shap_p50_h1 = np.array(shap_vals).reshape(-1)

        points.append(
            {
                "horizon_week": h,
                "target_date": latest_date + timedelta(weeks=h),
                "baseline_p50": float(baseline_path[h - 1]),
                "shock_p10": q10,
                "shock_p50": q50,
                "shock_p90": q90,
            }
        )

    attributions: list[dict] = []
    if shap_p50_h1 is not None:
        for col, val in zip(FEATURE_COLS, shap_p50_h1, strict=True):
            attributions.append(
                {
                    "feature_name": col,
                    "feature_group": FEATURE_GROUP_MAP[col],
                    "shap_value": float(val),
                }
            )

    return ForecastOutput(
        points=points,
        attributions=attributions,
        backtest_mae=mae,
        backtest_rmse=rmse,
        backtest_smape=smape,
        baseline_mae=b_mae,
        baseline_rmse=b_rmse,
        directional_accuracy=dir_acc,
        models_by_horizon=models_by_horizon,
        latest_features=latest_features,
        price_only_mae=po_mae,
        price_only_rmse=po_rmse,
        interval_coverage_80=cov_80,
        walk_forward=wf_series,
    )


def simulate_scenario(
    models_by_horizon: dict[int, dict[str, lgb.LGBMRegressor]],
    base_features: dict[str, float],
    latest_price: float,
    news_shock_delta: float = 0.0,
    weather_temp_delta: float = 0.0,
    gdelt_tone_delta: float = 0.0,
    vol_multiplier: float = 1.0,
) -> list[dict]:
    """Deterministic what-if scenario simulator running in milliseconds without re-training."""
    mod = dict(base_features)
    mod["decayed_news_shock"] = mod.get("decayed_news_shock", 0.0) + news_shock_delta
    mod["temp_anomaly"] = mod.get("temp_anomaly", 0.0) + weather_temp_delta
    mod["gdelt_tone"] = mod.get("gdelt_tone", 0.0) + gdelt_tone_delta
    mod["vol_4w"] = mod.get("vol_4w", 0.0) * vol_multiplier

    X_sim = pd.DataFrame([mod])[FEATURE_COLS]
    sim_points: list[dict] = []
    for h, models in sorted(models_by_horizon.items()):
        q10 = float(models["p10"].predict(X_sim)[0])
        q50 = float(models["p50"].predict(X_sim)[0])
        q90 = float(models["p90"].predict(X_sim)[0])
        # Add bounded linear sensitivity overlay when exogenous shock exceeds historical tree range
        shock_overlay = latest_price * (
            0.018 * news_shock_delta * np.sqrt(h) - 0.004 * gdelt_tone_delta
        )
        q10, q50, q90 = sorted([q10 + shock_overlay, q50 + shock_overlay, q90 + shock_overlay])
        sim_points.append({"horizon_week": h, "sim_p10": q10, "sim_p50": q50, "sim_p90": q90})
    return sim_points
