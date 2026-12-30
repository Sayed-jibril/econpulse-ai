from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path("/tmp/econpulse_data") if os.environ.get("VERCEL") else (PROJECT_ROOT / "data")
try:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
except OSError:
    pass


class AssetConfig(BaseModel):
    id: str
    symbol: str
    name: str
    category: str
    unit: str
    region: str
    lat: float
    lon: float
    fred_series: str | None = None
    keywords: list[str]
    rss_queries: list[str]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = f"sqlite:///{(DATA_DIR / 'econpulse.db').as_posix()}"
    fred_api_key: str = ""
    cerebras_api_key: str = ""
    gemini_api_key: str = ""
    groq_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"

    @property
    def normalized_database_url(self) -> str:
        url = self.database_url.strip()
        if url.startswith("postgres://"):
            return url.replace("postgres://", "postgresql+psycopg://", 1)
        if url.startswith("postgresql://") and "+psycopg" not in url:
            return url.replace("postgresql://", "postgresql+psycopg://", 1)
        return url


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


@lru_cache(maxsize=1)
def load_assets() -> list[AssetConfig]:
    config_path = PROJECT_ROOT / "config" / "assets.yaml"
    with config_path.open("r", encoding="utf-8") as fh:
        raw: dict[str, Any] = yaml.safe_load(fh)
    return [AssetConfig(**item) for item in raw.get("assets", [])]


def get_asset_map() -> dict[str, AssetConfig]:
    return {asset.id: asset for asset in load_assets()}
