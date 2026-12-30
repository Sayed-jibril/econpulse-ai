from __future__ import annotations

import streamlit as st

from econpulse.llm.briefing import answer_grounded_question
from econpulse.ui_data import get_selected_asset, load_all_backtest_summary, load_asset_bundle

asset = get_selected_asset()
bundle = load_asset_bundle(asset.id)
df_bench = load_all_backtest_summary()

st.title("Backtest benchmarks & grounded analyst Q&A")
st.caption("Rolling-origin cross-validation (1W ahead) and data-grounded Q&A assistant.")

with st.container(border=True):
    st.subheader("Cross-asset rolling-origin backtest comparison")
    if df_bench.empty:
        st.caption("No backtest runs recorded yet. Sync instruments from the sidebar.")
    else:
        st.dataframe(df_bench, hide_index=True, width="stretch")

st.divider()
st.subheader(f"Analyst Q&A — {asset.name}")
st.caption(
    "Responses are strictly grounded in stored Postgres metrics, SHAP drivers, and scored news."
)

if "qa_messages" not in st.session_state:
    st.session_state["qa_messages"] = {}
if asset.id not in st.session_state["qa_messages"]:
    st.session_state["qa_messages"][asset.id] = []

starter_col = st.container(horizontal=True)
starters = [
    "Why did the 4-week forecast move vs baseline?",
    "What are the top risk signals in recent news?",
    "How accurate is the model on rolling backtests?",
]
clicked_starter: str | None = None
for idx, q_text in enumerate(starters):
    if starter_col.button(q_text, key=f"starter_{asset.id}_{idx}"):
        clicked_starter = q_text

for msg in st.session_state["qa_messages"][asset.id]:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

prompt = st.chat_input(f"Ask about {asset.name} forecasts, drivers, or news shocks...")
active_q = clicked_starter or prompt

if active_q:
    st.session_state["qa_messages"][asset.id].append({"role": "user", "content": active_q})
    with st.chat_message("user"):
        st.markdown(active_q)

    with st.chat_message("assistant"):
        if bundle["metrics"] is None:
            reply = (
                "No forecast metrics are stored for this asset yet. Please sync the asset first."
            )
        else:
            with st.spinner("Synthesizing grounded response..."):
                reply, _ = answer_grounded_question(active_q, bundle["metrics"], bundle["news"])
        st.markdown(reply)
    st.session_state["qa_messages"][asset.id].append({"role": "assistant", "content": reply})
