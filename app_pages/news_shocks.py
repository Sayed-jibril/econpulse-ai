from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from econpulse.ui_data import get_selected_asset, load_asset_bundle

asset = get_selected_asset()
bundle = load_asset_bundle(asset.id)
news = bundle["news"]
df_gdelt: pd.DataFrame = bundle["df_gdelt"]

st.title(f"{asset.name} — News & risk signals")
st.caption("Deduplicated GDELT & RSS headlines scored into structured directional risk signals.")

df_news = pd.DataFrame(news)
avg_dir = float(df_news["direction"].mean()) if not df_news.empty else 0.0
dom_type = str(df_news["event_type"].mode().iloc[0]) if not df_news.empty else "none"

k1, k2, k3, k4 = st.columns([0.85, 1.35, 1.0, 1.0])
with k1:
    st.metric("Scored events", len(df_news))
with k2:
    st.metric("Dominant risk", dom_type.replace("_", " ").capitalize())
with k3:
    st.metric("Avg impact", f"{avg_dir:+.2f}")
with k4:
    st.metric("Temp anomaly", f"{bundle['weather_temp_anom']:+.2f} °C")

with st.container(border=True):
    st.subheader("Event stream")
    if df_news.empty:
        st.caption("No news events stored yet for this instrument.")
    else:
        all_types = sorted(df_news["event_type"].unique().tolist())
        f_col1, f_col2 = st.columns([2, 1], vertical_alignment="bottom")
        with f_col1:
            selected_types = st.pills(
                "Filter by event type",
                options=all_types,
                default=all_types,
                selection_mode="multi",
                key="news_type_pills",
            )
        with f_col2:
            search_q = st.text_input(
                "Search headlines",
                placeholder="e.g. OPEC, drought, tariff",
                key="news_search",
            )

        filtered = df_news.copy()
        if selected_types:
            filtered = filtered[filtered["event_type"].isin(selected_types)]
        if search_q.strip():
            mask = filtered["title"].str.contains(
                search_q.strip(), case=False, na=False
            ) | filtered["summary"].str.contains(search_q.strip(), case=False, na=False)
            filtered = filtered[mask]

        display_df = filtered[
            [
                "published_at",
                "event_type",
                "direction",
                "confidence",
                "title",
                "source_url",
            ]
        ].rename(
            columns={
                "published_at": "Published",
                "event_type": "Category",
                "direction": "Impact",
                "confidence": "Conf.",
                "title": "Headline",
                "source_url": "Link",
            }
        )
        st.dataframe(
            display_df,
            hide_index=True,
            width="stretch",
            column_config={
                "Published": st.column_config.DatetimeColumn(format="MM-DD HH:mm"),
                "Impact": st.column_config.NumberColumn(format="%+.2f"),
                "Conf.": st.column_config.ProgressColumn(
                    min_value=0.0, max_value=1.0, format="%.0%"
                ),
                "Headline": st.column_config.TextColumn("Headline", width="large"),
                "Link": st.column_config.LinkColumn("Source", display_text="Open"),
            },
        )

with st.container(border=True):
    if not df_gdelt.empty:
        st.subheader("GDELT historical media tone & volume")
        fig_g = go.Figure()
        fig_g.add_trace(
            go.Bar(
                x=df_gdelt["date"],
                y=df_gdelt["volume"],
                name="Article volume",
                marker_color="rgba(96, 165, 250, 0.35)",
                yaxis="y2",
            )
        )
        fig_g.add_trace(
            go.Scatter(
                x=df_gdelt["date"],
                y=df_gdelt["tone"].rolling(7, min_periods=1).mean(),
                name="7D avg tone",
                line=dict(color="#FBBF24", width=2),
            )
        )
        fig_g.update_layout(
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            margin=dict(l=12, r=12, t=12, b=12),
            height=290,
            hovermode="x unified",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
            yaxis=dict(title="Tone", gridcolor="#1E293B"),
            yaxis2=dict(title="Volume", overlaying="y", side="right", showgrid=False),
            xaxis=dict(gridcolor="#1E293B"),
        )
        st.plotly_chart(fig_g, width="stretch")
    elif not df_news.empty:
        st.subheader("Risk category breakdown & directional impact")
        cat_df = (
            df_news.groupby("event_type", as_index=False)
            .agg(count=("title", "count"), avg_dir=("direction", "mean"))
            .sort_values("count", ascending=True)
        )
        max_cnt = float(cat_df["count"].max()) or 1.0
        colors = ["#34D399" if v >= 0 else "#F87171" for v in cat_df["avg_dir"]]
        fig_c = go.Figure(
            go.Bar(
                x=cat_df["count"],
                y=cat_df["event_type"],
                orientation="h",
                marker_color=colors,
                text=[
                    f"{c} events ({d:+.2f})"
                    for c, d in zip(cat_df["count"], cat_df["avg_dir"], strict=True)
                ],
                textposition="outside",
                cliponaxis=False,
            )
        )
        fig_c.update_layout(
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            margin=dict(l=12, r=24, t=12, b=12),
            height=270,
            xaxis=dict(title="Article count", range=[0, max_cnt * 1.40], gridcolor="#1E293B"),
            yaxis=dict(automargin=True, gridcolor="rgba(0,0,0,0)"),
        )
        st.plotly_chart(fig_c, width="stretch")
    else:
        st.subheader("GDELT historical media tone & volume")
        st.caption("No media timeline data available yet.")
