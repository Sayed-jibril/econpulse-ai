from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class MarketSeries(Base):
    __tablename__ = "market_series"
    __table_args__ = (UniqueConstraint("asset_id", "obs_date", "source", name="uq_market_obs"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_id: Mapped[str] = mapped_column(String(64), index=True)
    obs_date: Mapped[date] = mapped_column(Date, index=True)
    source: Mapped[str] = mapped_column(String(32))
    open: Mapped[float | None] = mapped_column(Float, nullable=True)
    high: Mapped[float | None] = mapped_column(Float, nullable=True)
    low: Mapped[float | None] = mapped_column(Float, nullable=True)
    close: Mapped[float] = mapped_column(Float)
    volume: Mapped[float | None] = mapped_column(Float, nullable=True)


class WeatherObservation(Base):
    __tablename__ = "weather_observations"
    __table_args__ = (UniqueConstraint("asset_id", "obs_date", name="uq_weather_obs"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_id: Mapped[str] = mapped_column(String(64), index=True)
    obs_date: Mapped[date] = mapped_column(Date, index=True)
    temp_mean_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    precip_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    temp_anomaly_c: Mapped[float] = mapped_column(Float, default=0.0)
    precip_anomaly_mm: Mapped[float] = mapped_column(Float, default=0.0)


class NewsEvent(Base):
    __tablename__ = "news_events"
    __table_args__ = (UniqueConstraint("asset_id", "url_hash", name="uq_news_asset_url"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_id: Mapped[str] = mapped_column(String(64), index=True)
    url_hash: Mapped[str] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(512))
    source_name: Mapped[str] = mapped_column(String(128))
    source_url: Mapped[str] = mapped_column(String(1024))
    published_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    event_type: Mapped[str] = mapped_column(String(64))
    direction: Mapped[float] = mapped_column(Float)
    magnitude: Mapped[float] = mapped_column(Float)
    confidence: Mapped[float] = mapped_column(Float)
    summary: Mapped[str] = mapped_column(Text)
    provider: Mapped[str] = mapped_column(String(64), default="heuristic")


class GdeltDailySignal(Base):
    __tablename__ = "gdelt_daily_signals"
    __table_args__ = (UniqueConstraint("asset_id", "obs_date", name="uq_gdelt_obs"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_id: Mapped[str] = mapped_column(String(64), index=True)
    obs_date: Mapped[date] = mapped_column(Date, index=True)
    article_volume: Mapped[float] = mapped_column(Float, default=0.0)
    avg_tone: Mapped[float] = mapped_column(Float, default=0.0)


class ForecastRun(Base):
    __tablename__ = "forecast_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_id: Mapped[str] = mapped_column(String(64), index=True)
    run_timestamp: Mapped[datetime] = mapped_column(DateTime, index=True)
    model_name: Mapped[str] = mapped_column(String(64))
    backtest_mae: Mapped[float | None] = mapped_column(Float, nullable=True)
    backtest_rmse: Mapped[float | None] = mapped_column(Float, nullable=True)
    backtest_smape: Mapped[float | None] = mapped_column(Float, nullable=True)
    baseline_mae: Mapped[float | None] = mapped_column(Float, nullable=True)
    baseline_rmse: Mapped[float | None] = mapped_column(Float, nullable=True)
    directional_accuracy: Mapped[float | None] = mapped_column(Float, nullable=True)


class ForecastPoint(Base):
    __tablename__ = "forecast_points"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("forecast_runs.id", ondelete="CASCADE"), index=True
    )
    asset_id: Mapped[str] = mapped_column(String(64), index=True)
    target_date: Mapped[date] = mapped_column(Date, index=True)
    horizon_week: Mapped[int] = mapped_column(Integer)
    baseline_p50: Mapped[float] = mapped_column(Float)
    shock_p10: Mapped[float] = mapped_column(Float)
    shock_p50: Mapped[float] = mapped_column(Float)
    shock_p90: Mapped[float] = mapped_column(Float)


class FeatureAttribution(Base):
    __tablename__ = "feature_attributions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("forecast_runs.id", ondelete="CASCADE"), index=True
    )
    asset_id: Mapped[str] = mapped_column(String(64), index=True)
    feature_name: Mapped[str] = mapped_column(String(64))
    feature_group: Mapped[str] = mapped_column(String(64))
    shap_value: Mapped[float] = mapped_column(Float)


class ExecutiveBrief(Base):
    __tablename__ = "executive_briefs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_id: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    provider: Mapped[str] = mapped_column(String(64))
    brief_markdown: Mapped[str] = mapped_column(Text)
    metrics_json: Mapped[str] = mapped_column(Text)


class PipelineRun(Base):
    __tablename__ = "pipeline_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(32))
    rows_ingested: Mapped[int] = mapped_column(Integer, default=0)
    news_scored: Mapped[int] = mapped_column(Integer, default=0)
    llm_provider: Mapped[str] = mapped_column(String(64), default="none")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
