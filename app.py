from __future__ import annotations

import streamlit as st

from econpulse.config import load_assets
from econpulse.ingest.market import fetch_live_quote
from econpulse.pipeline import run_asset_pipeline, run_full_pipeline
from econpulse.ui_data import get_selected_asset, load_latest_pipeline_run

st.set_page_config(
    page_title="EconPulse AI",
    page_icon=":material/monitoring:",
    layout="wide",
    initial_sidebar_state="expanded",
)

assets = load_assets()
if "selected_asset_id" not in st.session_state:
    st.session_state["selected_asset_id"] = assets[0].id
if "live_quotes" not in st.session_state:
    st.session_state["live_quotes"] = {}

with st.sidebar:
    st.markdown("### :material/monitoring: EconPulse AI")
    st.caption("Macro & commodity shock intelligence")
    st.divider()

    asset_names = {a.id: f"{a.name} ({a.symbol})" for a in assets}
    selected_id = st.selectbox(
        "Tracked instrument",
        options=[a.id for a in assets],
        format_func=lambda aid: asset_names[aid],
        key="selected_asset_id",
    )
    active_asset = get_selected_asset()

    # Live 15-min quote card in sidebar
    quote = st.session_state["live_quotes"].get(active_asset.id)
    with st.container(border=True):
        st.caption(f"{active_asset.category} · {active_asset.region}")
        if quote and quote.get("price") is not None:
            st.metric(
                label=f"Live quote ({active_asset.unit})",
                value=f"{quote['price']:,.2f}",
                delta=f"{quote['change_pct']:+.2f}% (5d)",
            )
        else:
            st.caption("Click below to fetch 15m delayed quote.")
        if st.button(
            "Refresh live quote",
            icon=":material/refresh:",
            width="stretch",
            key="sidebar_refresh_quote",
        ):
            with st.spinner("Fetching quote..."):
                st.session_state["live_quotes"][active_asset.id] = fetch_live_quote(active_asset)
            st.rerun()

    st.divider()
    st.caption("Data pipeline")
    latest_run = load_latest_pipeline_run()
    if latest_run:
        ts_str = latest_run["started_at"].strftime("%Y-%m-%d %H:%M UTC")
        st.caption(f"Last sync: `{ts_str}`")
        st.caption(f"LLM tier: `{latest_run['llm_provider']}`")
    else:
        st.caption("No pipeline run recorded yet.")

    if st.button(
        "Sync active asset",
        icon=":material/sync:",
        width="stretch",
        key="sidebar_sync_asset",
    ):
        with st.spinner(f"Updating {active_asset.name}..."):
            run_asset_pipeline(active_asset, include_gdelt_history=True)
            st.cache_data.clear()
            st.cache_resource.clear()
        st.toast(f"{active_asset.name} synced.", icon=":material/check_circle:")
        st.rerun()

    if st.button(
        "Sync all instruments",
        icon=":material/cloud_sync:",
        width="stretch",
        key="sidebar_sync_all",
    ):
        with st.spinner("Running full pipeline across all assets..."):
            run_full_pipeline()
            st.cache_data.clear()
            st.cache_resource.clear()
        st.toast("All instruments synced.", icon=":material/check_circle:")
        st.rerun()

pages = [
    st.Page(
        "app_pages/overview.py", title="Market overview", icon=":material/monitoring:", default=True
    ),
    st.Page("app_pages/simulator.py", title="Shock simulator", icon=":material/tune:"),
    st.Page("app_pages/news_shocks.py", title="News & risk signals", icon=":material/newspaper:"),
    st.Page(
        "app_pages/backtest_qa.py", title="Backtests & analyst Q&A", icon=":material/analytics:"
    ),
]

nav = st.navigation(pages)
nav.run()
