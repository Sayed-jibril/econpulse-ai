from __future__ import annotations

import json
import logging
import re

from econpulse.llm.client import FreeLLMRouter
from econpulse.schemas import ForecastMetricsSummary

logger = logging.getLogger(__name__)


def _deterministic_brief(summary: ForecastMetricsSummary, recent_news: list[dict]) -> str:
    """Zero-hallucination structured executive brief generated deterministically."""
    direction_word = (
        "upside pressure"
        if summary.delta_pct > 0.25
        else ("downside pressure" if summary.delta_pct < -0.25 else "sideways consolidation")
    )
    spread = summary.shock_p90 - summary.shock_p10
    driver_lines = "\n".join(
        f"- **{d['feature_group']}**: {float(d['shap_value']):+.3f} ({summary.unit})"
        for d in summary.top_drivers[:4]
    ) or "- Price momentum and seasonal structure dominate current signal."

    news_lines = "\n".join(
        f"- **[{n['event_type']}]** {n['summary']} *(impact `{n['direction']:+.2f}`, conf `{n['confidence']:.0%}`)*"
        for n in recent_news[:4]
    ) or "- No high-magnitude breaking shock events detected in the latest window."

    mae_txt = f"{summary.backtest_mae:.2f}" if summary.backtest_mae is not None else "N/A"
    smape_txt = f"{summary.backtest_smape:.2f}%" if summary.backtest_smape is not None else "N/A"

    return (
        f"### {summary.asset_name} — {summary.horizon_weeks}-Week Outlook\n\n"
        f"**Executive Summary:** Spot sits at **{summary.latest_price:,.2f} {summary.unit}** "
        f"(as of {summary.latest_date}). The shock-adjusted LightGBM median forecast projects "
        f"**{summary.shock_p50:,.2f} {summary.unit}** ({summary.delta_pct:+.2f}% vs. spot), "
        f"indicating **{direction_word}** relative to the pure statistical baseline of "
        f"**{summary.baseline_p50:,.2f} {summary.unit}**. The 80% prediction interval spans "
        f"**{summary.shock_p10:,.2f} – {summary.shock_p90:,.2f} {summary.unit}** (width: {spread:,.2f}).\n\n"
        f"#### Quantitative SHAP Drivers\n{driver_lines}\n\n"
        f"#### Active Risk Signals\n{news_lines}\n\n"
        f"#### Model Validation\n"
        f"Rolling-origin backtest MAE: **{mae_txt} {summary.unit}** | sMAPE: **{smape_txt}**."
    )


def generate_executive_brief(summary: ForecastMetricsSummary, recent_news: list[dict]) -> tuple[str, str]:
    """Generate a grounded executive brief using free LLM if available, else deterministic template."""
    router = FreeLLMRouter()
    if not router.available_providers():
        return _deterministic_brief(summary, recent_news), "deterministic"

    context_payload = {
        "metrics": summary.model_dump(mode="json"),
        "recent_news": recent_news[:5],
    }
    sys_prompt = (
        "You are a senior macro & commodity strategist writing a concise, institutional-grade executive brief. "
        "CRITICAL RULE: Use ONLY the exact numbers provided in the JSON context. Never invent or recalculate figures. "
        "Structure with: 1) Headline Outlook, 2) Baseline vs. Shock-Adjusted Comparison, 3) Key Drivers & News Risks."
    )
    usr_prompt = f"Grounded Context JSON:\n{json.dumps(context_payload, indent=2)}"
    try:
        text, provider = router.complete(sys_prompt, usr_prompt, json_mode=False)
        return text.strip(), provider
    except Exception as exc:
        logger.warning("LLM brief failed (%s); falling back to deterministic brief.", exc)
        return _deterministic_brief(summary, recent_news), "deterministic"


def _smart_local_analyst(
    question: str,
    summary: ForecastMetricsSummary,
    recent_news: list[dict],
    forecast_points: list[dict],
    cross_asset: list[dict],
) -> str:
    """Multi-intent quantitative analyst engine grounded in live DB metrics, SHAP, and cross-asset data."""
    q = question.lower().strip()

    # 0. Greeting / conversational / help intent
    if len(q) <= 30 and re.search(r"\b(hi|high|hello|hey|yo|greetings|morning|evening|help|thanks|thank you)\b", q):
        if any(w in q for w in ("thanks", "thank you")):
            return (
                f"You're welcome! Let me know if you'd like to explore {summary.asset_name}'s "
                f"4-week forecast, SHAP drivers, or compare it against any of the other 17 tracked markets."
            )
        return (
            f"Hello! I'm the EconPulse AI Analyst. I'm currently tracking {summary.asset_name} "
            f"(Spot: {summary.latest_price:,.2f} {summary.unit}, 4W Shock P50: {summary.shock_p50:,.2f}, {summary.delta_pct:+.2f}%).\n\n"
            f"Ask me anything about:\n"
            f"- Forecasts & Confidence Bands: \"What is the Week 2 forecast?\" or \"What is the P10 to P90 range?\"\n"
            f"- Drivers & Risk Catalysts: \"Why did the forecast move?\" or \"What is the weather impact?\"\n"
            f"- Cross-Asset Comparisons: \"Compare WTI to COMEX Gold\" or \"Which markets have the strongest upside?\"\n"
            f"- Model Validation: \"How accurate is the rolling backtest?\""
        )

    # 1. Check if user asked about another specific instrument by name/symbol first
    for item in cross_asset:
        if item["asset_id"] != summary.asset_id and (
            item["name"].lower() in q or item["symbol"].lower() in q
        ):
            return (
                f"Cross-Asset Comparison — {summary.asset_name} vs. {item['name']} ({item['symbol']}):\n\n"
                f"- {summary.asset_name}: Spot {summary.latest_price:,.2f} {summary.unit} | 4W Expected Return {summary.delta_pct:+.2f}%\n"
                f"- {item['name']}: Spot {item['latest_price']:,.2f} | 4W Expected Return {item['expected_return_4w_pct']:+.2f}% | "
                f"Ann. Vol {item['ann_volatility_pct']:.1f}% ({item['regime']} regime)\n\n"
                f"Select {item['name']} in the left Watchlist to inspect its full SHAP drivers and news feed."
            )

    # 2. Cross-asset ranking / comparison queries
    if any(k in q for k in ("compare", "highest", "strongest", "best", "worst", "bullish asset", "bearish asset", "most volatile", "across", "all asset", "market")):
        if cross_asset:
            by_ret = sorted(cross_asset, key=lambda x: x["expected_return_4w_pct"], reverse=True)
            top_bull = by_ret[:3]
            top_bear = by_ret[-3:][::-1]
            by_vol = sorted(cross_asset, key=lambda x: x["ann_volatility_pct"], reverse=True)[:3]
            bull_lines = "\n".join(
                f"- {a['name']} ({a['symbol']}): {a['expected_return_4w_pct']:+.2f}% 4W upside (Spot {a['latest_price']:,.2f})"
                for a in top_bull
            )
            bear_lines = "\n".join(
                f"- {a['name']} ({a['symbol']}): {a['expected_return_4w_pct']:+.2f}% 4W outlook (Spot {a['latest_price']:,.2f})"
                for a in top_bear
            )
            vol_lines = "\n".join(
                f"- {a['name']} ({a['symbol']}): {a['ann_volatility_pct']:.1f}% ann. vol ({a['regime']} regime)"
                for a in by_vol
            )
            return (
                f"Cross-Asset Quantitative Scan ({len(cross_asset)} Tracked Markets):\n\n"
                f"Strongest 4-Week Upside Projections:\n{bull_lines}\n\n"
                f"Weakest / Most Bearish 4-Week Projections:\n{bear_lines}\n\n"
                f"Highest Realized Volatility (12W):\n{vol_lines}"
            )

    # 2. Specific horizon query (W+1..W+4)
    for w in (1, 2, 3, 4):
        if any(tok in q for tok in (f"week {w}", f"w+{w}", f"{w}w", f"{w} week")):
            pt = next((p for p in forecast_points if p["horizon_week"] == w), None)
            if pt:
                chg = ((pt["shock_p50"] - summary.latest_price) / summary.latest_price * 100.0) if summary.latest_price else 0.0
                return (
                    f"{summary.asset_name} — Week +{w} ({pt['target_date']}) Forecast:\n\n"
                    f"- Median Shock-Adjusted P50: {pt['shock_p50']:,.2f} {summary.unit} ({chg:+.2f}% vs. spot {summary.latest_price:,.2f})\n"
                    f"- Statistical Baseline (AutoETS): {pt['baseline_p50']:,.2f} {summary.unit}\n"
                    f"- 80% Confidence Band (P10–P90): {pt['shock_p10']:,.2f} – {pt['shock_p90']:,.2f} {summary.unit}"
                )

    # 3. Weather / climate impact query
    if any(k in q for k in ("weather", "drought", "rain", "temp", "climate", "frost")):
        weather_shap = next(
            (float(d["shap_value"]) for d in summary.top_drivers if "Weather" in str(d["feature_group"])),
            0.0,
        )
        return (
            f"Weather & Climate Impact on {summary.asset_name}:\n\n"
            f"- Current 30-Day Regional Temperature Anomaly: {summary.weather_anomaly_score:+.2f} °C\n"
            f"- Quantitative SHAP Contribution (1W): {weather_shap:+.3f} {summary.unit}\n\n"
            f"Open-Meteo observations are aligned weekly with historical prices so drought or freeze shocks directly shift the LightGBM quantile forecast."
        )

    # 4. What-if / scenario query
    if any(k in q for k in ("what if", "simulate", "scenario", "shock", "spike", "crash")):
        return (
            f"Scenario Sensitivity for {summary.asset_name}:\n\n"
            f"Our Shock-Adjusted LightGBM model currently prices in a decayed news shock of {summary.decayed_news_shock:+.3f}, "
            f"shifting the 4W median to {summary.shock_p50:,.2f} {summary.unit} vs. the {summary.baseline_p50:,.2f} statistical baseline.\n\n"
            f"For an instant quantitative stress test, open the Shock Simulator tab and adjust the News/Supply Shock (+1.5 to -1.5), "
            f"Temperature Anomaly (±5°C), or Volatility Multiplier (0.5x–2.5x) sliders."
        )

    # 5. News & geopolitical risk query
    if any(k in q for k in ("news", "risk", "headline", "event", "war", "opec", "tariff", "supply", "catalyst")):
        top_n = "\n".join(
            f"- [{n['event_type'].replace('_', ' ')}] {n['summary']} (impact {n['direction']:+.2f}, conf {n['confidence']:.0%})"
            for n in recent_news[:5]
        ) or "- No recent risk events stored."
        return (
            f"Top Risk Catalysts for {summary.asset_name}:\n"
            f"- Decayed News Shock Score: {summary.decayed_news_shock:+.3f}\n"
            f"- Regional Temp Anomaly: {summary.weather_anomaly_score:+.2f} °C\n\n"
            f"{top_n}"
        )

    # 6. Backtest / accuracy / reliability query
    if any(k in q for k in ("backtest", "accura", "mae", "rmse", "smape", "error", "reliable", "trust", "perform")):
        mae = f"{summary.backtest_mae:.3f}" if summary.backtest_mae is not None else "N/A"
        rmse = f"{summary.backtest_rmse:.3f}" if summary.backtest_rmse is not None else "N/A"
        smape = f"{summary.backtest_smape:.2f}%" if summary.backtest_smape is not None else "N/A"
        return (
            f"Model Validation Summary for {summary.asset_name} (12-Week Rolling-Origin CV):\n\n"
            f"- 1W Shock-LGBM MAE: {mae} {summary.unit}\n"
            f"- 1W Shock-LGBM RMSE: {rmse} {summary.unit}\n"
            f"- 1W sMAPE: {smape}\n\n"
            f"You can inspect the 3-model ablation (Statistical Baseline vs. Price-Only LightGBM vs. Shock-Augmented LightGBM) and weekly residuals in the charts above."
        )

    # 7. P10 / P90 uncertainty range query
    if any(k in q for k in ("p10", "p90", "band", "range", "interval", "uncertain", "confidence")):
        spread = summary.shock_p90 - summary.shock_p10
        return (
            f"4-Week Probabilistic Range for {summary.asset_name}:\n\n"
            f"- P10 (Downside 10th percentile): {summary.shock_p10:,.2f} {summary.unit}\n"
            f"- P50 (Median forecast): {summary.shock_p50:,.2f} {summary.unit}\n"
            f"- P90 (Upside 90th percentile): {summary.shock_p90:,.2f} {summary.unit}\n"
            f"- Total 80% Interval Width: {spread:,.2f} {summary.unit}"
        )

    # 8. Directional / trend / SHAP drivers / general outlook
    top_driver = summary.top_drivers[0] if summary.top_drivers else None
    driver_lines = "\n".join(
        f"- {d['feature_group']}: {float(d['shap_value']):+.3f} {summary.unit}"
        for d in summary.top_drivers[:4]
    )
    bias = (
        "bullish (upward pressure)"
        if summary.delta_pct > 0.5
        else ("bearish (downward pressure)" if summary.delta_pct < -0.5 else "neutral / range-bound")
    )
    ladder_lines = "\n".join(
        f"- W+{p['horizon_week']} ({p['target_date']}): {p['shock_p50']:,.2f} {summary.unit} (band {p['shock_p10']:,.2f}–{p['shock_p90']:,.2f})"
        for p in forecast_points
    )
    top_news_note = (
        f"\nKey News Catalyst: {recent_news[0]['summary']} (impact {recent_news[0]['direction']:+.2f})."
        if recent_news
        else ""
    )
    top_driver_note = (
        f" The strongest quantitative driver is {top_driver['feature_group']} ({float(top_driver['shap_value']):+.3f} {summary.unit})."
        if top_driver
        else ""
    )

    return (
        f"{summary.asset_name} Outlook — {bias.capitalize()} ({summary.delta_pct:+.2f}% over 4W):\n\n"
        f"Spot closed at {summary.latest_price:,.2f} {summary.unit} ({summary.latest_date}). "
        f"Our Shock-Adjusted LightGBM model projects {summary.shock_p50:,.2f} {summary.unit} at Week +4, "
        f"compared to the AutoETS statistical baseline of {summary.baseline_p50:,.2f} {summary.unit}.{top_driver_note}"
        f"{top_news_note}\n\n"
        f"4-Week Forecast Ladder:\n{ladder_lines}\n\n"
        f"SHAP Feature Attribution (1W):\n{driver_lines}"
    )


def answer_grounded_question(
    question: str,
    summary: ForecastMetricsSummary,
    recent_news: list[dict],
    forecast_points: list[dict] | None = None,
    cross_asset: list[dict] | None = None,
    history: list[dict] | None = None,
) -> tuple[str, str]:
    """Answer analyst Q&A grounded in verified Postgres metrics, 4W ladder, SHAP, news, and cross-asset data."""
    fc_pts = forecast_points or []
    ca_ctx = cross_asset or []
    router = FreeLLMRouter()

    if not router.available_providers():
        return _smart_local_analyst(question, summary, recent_news, fc_pts, ca_ctx), "quant-analyst-engine"

    context = {
        "question": question,
        "conversation_history": (history or [])[-4:],
        "active_asset_metrics": summary.model_dump(mode="json"),
        "forecast_ladder_4w": fc_pts,
        "recent_news": recent_news[:8],
        "cross_asset_summary": ca_ctx[:18],
    }
    sys_prompt = (
        "You are EconPulse AI's senior quantitative macro strategist. Answer the user's question directly, "
        "insightfully, and concisely using ONLY the provided grounded JSON data (active asset metrics, 4-week ladder, "
        "SHAP drivers, recent news, and cross-asset summary). Never invent numbers."
    )
    try:
        answer, provider = router.complete(sys_prompt, json.dumps(context, indent=2), json_mode=False)
        return answer.strip(), provider
    except Exception as exc:
        logger.warning("LLM Q&A failed (%s); using local quant analyst engine.", exc)
        return _smart_local_analyst(question, summary, recent_news, fc_pts, ca_ctx), "quant-analyst-engine"
