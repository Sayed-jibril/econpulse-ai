from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from econpulse.models.forecaster import simulate_scenario
from econpulse.ui_data import get_selected_asset, get_simulator_model, load_asset_bundle

asset = get_selected_asset()
bundle = load_asset_bundle(asset.id)
sim_model = get_simulator_model(asset.id)

st.title(f"{asset.name} — What-if shock simulator")
st.caption(
    "Adjust exogenous shock levers to re-run the trained LightGBM quantile models in real time."
)

if sim_model is None or not bundle["fcst_points"]:
    st.info(
        "Run **Sync active asset** in the sidebar first to train the simulator model.",
        title="Model not ready",
    )
    st.stop()

if "sim_news" not in st.session_state:
    st.session_state["sim_news"] = 0.0
if "sim_weather" not in st.session_state:
    st.session_state["sim_weather"] = 0.0
if "sim_tone" not in st.session_state:
    st.session_state["sim_tone"] = 0.0
if "sim_vol" not in st.session_state:
    st.session_state["sim_vol"] = 1.0

latest_price = float(bundle["df_mkt"]["close"].iloc[-1])
base_points = bundle["fcst_points"]

col_ctrl, col_viz = st.columns([1.0, 1.8], gap="medium")

with col_ctrl:
    with st.container(border=True):
        st.subheader("Scenario presets")
        preset_row = st.container(horizontal=True)
        with preset_row:
            if st.button("Reset", key="preset_reset"):
                st.session_state["sim_news"] = 0.0
                st.session_state["sim_weather"] = 0.0
                st.session_state["sim_tone"] = 0.0
                st.session_state["sim_vol"] = 1.0
                st.rerun()
            if st.button("Supply spike", key="preset_supply"):
                st.session_state["sim_news"] = 1.0
                st.session_state["sim_weather"] = 2.0
                st.session_state["sim_tone"] = -2.5
                st.session_state["sim_vol"] = 1.6
                st.rerun()
            if st.button("Demand slump", key="preset_slump"):
                st.session_state["sim_news"] = -0.9
                st.session_state["sim_weather"] = 0.0
                st.session_state["sim_tone"] = -1.5
                st.session_state["sim_vol"] = 1.3
                st.rerun()

        st.divider()
        st.subheader("Exogenous shock levers")
        news_delta = st.slider(
            "News / supply shock delta",
            min_value=-1.5,
            max_value=1.5,
            step=0.1,
            key="sim_news",
            help="Positive = supply disruption / bullish spike; Negative = glut / ceasefire / demand drop.",
        )
        weather_delta = st.slider(
            "Temperature anomaly delta (°C)",
            min_value=-5.0,
            max_value=5.0,
            step=0.5,
            key="sim_weather",
        )
        tone_delta = st.slider(
            "GDELT media tone shift",
            min_value=-5.0,
            max_value=5.0,
            step=0.5,
            key="sim_tone",
        )
        vol_mult = st.slider(
            "Volatility regime multiplier",
            min_value=0.5,
            max_value=2.5,
            step=0.1,
            key="sim_vol",
        )

sim_points = simulate_scenario(
    models_by_horizon=sim_model.models_by_horizon,
    base_features=sim_model.latest_features,
    latest_price=latest_price,
    news_shock_delta=news_delta,
    weather_temp_delta=weather_delta,
    gdelt_tone_delta=tone_delta,
    vol_multiplier=vol_mult,
)

with col_viz:
    with st.container(border=True):
        st.subheader("Current forecast vs. simulated scenario")
        weeks = [0] + [p["horizon_week"] for p in base_points]
        labels = ["Spot"] + [f"W+{p['horizon_week']}" for p in base_points]
        curr_p50 = [latest_price] + [p["shock_p50"] for p in base_points]
        sim_p10 = [latest_price] + [s["sim_p10"] for s in sim_points]
        sim_p50 = [latest_price] + [s["sim_p50"] for s in sim_points]
        sim_p90 = [latest_price] + [s["sim_p90"] for s in sim_points]

        fig = go.Figure()
        fig.add_trace(
            go.Scatter(
                x=labels + labels[::-1],
                y=sim_p90 + sim_p10[::-1],
                fill="toself",
                fillcolor="rgba(52, 211, 153, 0.14)",
                line=dict(color="rgba(255,255,255,0)"),
                hoverinfo="skip",
                name="Simulated P10–P90",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=labels,
                y=curr_p50,
                mode="lines+markers",
                line=dict(color="#60A5FA", width=2, dash="dash"),
                name="Current shock-adjusted P50",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=labels,
                y=sim_p50,
                mode="lines+markers",
                line=dict(color="#34D399", width=3),
                name="Simulated scenario P50",
            )
        )
        fig.update_layout(
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            margin=dict(l=12, r=12, t=12, b=12),
            height=340,
            hovermode="x unified",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
            yaxis=dict(title=asset.unit, gridcolor="#1E293B"),
            xaxis=dict(gridcolor="#1E293B"),
        )
        st.plotly_chart(fig, width="stretch")

    with st.container(border=True):
        st.subheader("Horizon comparison")
        table_rows = []
        for bp, sp in zip(base_points, sim_points, strict=True):
            diff_pct = (
                ((sp["sim_p50"] - bp["shock_p50"]) / bp["shock_p50"] * 100.0)
                if bp["shock_p50"]
                else 0.0
            )
            table_rows.append(
                {
                    "Horizon": f"W+{bp['horizon_week']}",
                    "Date": bp["target_date"].isoformat(),
                    "Current": round(bp["shock_p50"], 2),
                    "Sim P10": round(sp["sim_p10"], 2),
                    "Sim P50": round(sp["sim_p50"], 2),
                    "Sim P90": round(sp["sim_p90"], 2),
                    "Delta": f"{diff_pct:+.2f}%",
                }
            )
        st.dataframe(pd.DataFrame(table_rows), hide_index=True, width="stretch")
