from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from econpulse.ui_data import get_selected_asset, load_asset_bundle

asset = get_selected_asset()
bundle = load_asset_bundle(asset.id)

st.title(f"{asset.name} — Market & forecast overview")
st.caption(f"Symbol: `{asset.symbol}` · Unit: `{asset.unit}` · Region: {asset.region}")

df_mkt: pd.DataFrame = bundle["df_mkt"]
fcst_points: list[dict] = bundle["fcst_points"]
metrics = bundle["metrics"]

if df_mkt.empty or not fcst_points:
    st.info(
        "No forecast data found for this instrument yet. Click **Sync active asset** in the sidebar to ingest market, weather, and news data.",
        title="Pipeline initialization required",
    )
    st.stop()

latest_price = float(df_mkt["close"].iloc[-1])
prev_week_price = float(df_mkt["close"].iloc[-6]) if len(df_mkt) > 6 else latest_price
spot_chg_pct = (
    ((latest_price - prev_week_price) / prev_week_price * 100.0) if prev_week_price else 0.0
)

h4 = fcst_points[-1]
shock_delta_pct = ((h4["shock_p50"] - latest_price) / latest_price * 100.0) if latest_price else 0.0
base_delta_pct = (
    ((h4["baseline_p50"] - latest_price) / latest_price * 100.0) if latest_price else 0.0
)
decayed_shock = metrics.decayed_news_shock if metrics else 0.0

c1, c2, c3, c4 = st.columns(4)
with c1:
    st.metric(
        label=f"Spot close ({asset.unit})",
        value=f"{latest_price:,.2f}",
        delta=f"{spot_chg_pct:+.2f}% (1W)",
    )
with c2:
    st.metric(
        label="4W shock-adjusted P50",
        value=f"{h4['shock_p50']:,.2f}",
        delta=f"{shock_delta_pct:+.2f}% vs spot",
    )
with c3:
    st.metric(
        label="4W statistical baseline",
        value=f"{h4['baseline_p50']:,.2f}",
        delta=f"{base_delta_pct:+.2f}% vs spot",
    )
with c4:
    shock_label = (
        "Bullish risk"
        if decayed_shock > 0.15
        else ("Bearish risk" if decayed_shock < -0.15 else "Neutral")
    )
    st.metric(
        label="Decayed news shock",
        value=f"{decayed_shock:+.3f}",
        delta=shock_label,
        delta_color="off",
    )

# Main Interactive Forecast Fan Chart
with st.container(border=True):
    header_col, range_col = st.columns([3, 1], vertical_alignment="center")
    with header_col:
        st.subheader("Historical price & 4-week probabilistic forecast")
    with range_col:
        lookback = st.segmented_control(
            "History window",
            options=["3M", "6M", "1Y", "All"],
            default="6M",
            label_visibility="collapsed",
            key="overview_lookback",
        )

    days_map = {"3M": 90, "6M": 180, "1Y": 365, "All": len(df_mkt)}
    n_days = days_map.get(lookback or "6M", 180)
    df_plot = df_mkt.tail(n_days).copy()

    fc_dates = [df_plot["date"].iloc[-1]] + [p["target_date"] for p in fcst_points]
    fc_p10 = [latest_price] + [p["shock_p10"] for p in fcst_points]
    fc_p50 = [latest_price] + [p["shock_p50"] for p in fcst_points]
    fc_p90 = [latest_price] + [p["shock_p90"] for p in fcst_points]
    fc_base = [latest_price] + [p["baseline_p50"] for p in fcst_points]

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=fc_dates + fc_dates[::-1],
            y=fc_p90 + fc_p10[::-1],
            fill="toself",
            fillcolor="rgba(96, 165, 250, 0.16)",
            line=dict(color="rgba(255,255,255,0)"),
            hoverinfo="skip",
            name="P10–P90 confidence band",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=df_plot["date"],
            y=df_plot["close"],
            mode="lines",
            line=dict(color="#CBD5E1", width=2),
            name="Historical close",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=fc_dates,
            y=fc_base,
            mode="lines+markers",
            line=dict(color="#94A3B8", width=2, dash="dash"),
            marker=dict(size=6),
            name="Statistical baseline (AutoETS)",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=fc_dates,
            y=fc_p50,
            mode="lines+markers",
            line=dict(color="#60A5FA", width=3),
            marker=dict(size=7),
            name="Shock-adjusted P50 (LightGBM)",
        )
    )
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=12, r=12, t=12, b=12),
        height=390,
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        yaxis=dict(title=asset.unit, gridcolor="#1E293B"),
        xaxis=dict(gridcolor="#1E293B"),
    )
    st.plotly_chart(fig, width="stretch")

# Two-column Executive Brief + SHAP Drivers
col_brief, col_shap = st.columns([1.15, 1.0], gap="medium")

with col_brief:
    with st.container(border=True, height="stretch"):
        st.subheader("Executive outlook brief")
        st.caption(f"Grounded synthesis · Generator: `{bundle['brief_provider']}`")
        if bundle["brief_md"]:
            st.markdown(bundle["brief_md"])
        else:
            st.caption("No executive brief available yet.")

with col_shap:
    with st.container(border=True, height="stretch"):
        st.subheader("SHAP driver attribution (1W horizon)")
        st.caption("Exact marginal contribution to median forecast")
        attrs = bundle["attributions"]
        if attrs:
            df_attr = (
                pd.DataFrame(attrs)
                .groupby("feature_group", as_index=False)["shap_value"]
                .sum()
                .sort_values("shap_value", key=lambda s: s.abs(), ascending=True)
            )
            max_abs = float(df_attr["shap_value"].abs().max()) or 1.0
            pad = max_abs * 1.45
            colors = ["#34D399" if v >= 0 else "#F87171" for v in df_attr["shap_value"]]
            fig_shap = go.Figure(
                go.Bar(
                    x=df_attr["shap_value"],
                    y=df_attr["feature_group"],
                    orientation="h",
                    marker_color=colors,
                    text=[f"{v:+.3f}" for v in df_attr["shap_value"]],
                    textposition="outside",
                    cliponaxis=False,
                )
            )
            fig_shap.update_layout(
                template="plotly_dark",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(l=8, r=24, t=12, b=12),
                height=320,
                xaxis=dict(
                    title=f"Impact ({asset.unit})",
                    range=[-pad, pad],
                    gridcolor="#1E293B",
                    zerolinecolor="#475569",
                ),
                yaxis=dict(automargin=True, gridcolor="rgba(0,0,0,0)"),
            )
            st.plotly_chart(fig_shap, width="stretch")
        else:
            st.caption("No SHAP attributions computed yet.")
