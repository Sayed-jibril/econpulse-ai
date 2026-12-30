from __future__ import annotations

import hashlib
import logging
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus

import feedparser
import pandas as pd
import requests
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from econpulse.config import AssetConfig
from econpulse.db.models import GdeltDailySignal

logger = logging.getLogger(__name__)


def url_hash(url: str) -> str:
    return hashlib.sha256(url.strip().encode("utf-8")).hexdigest()[:32]


def fetch_gdelt_timeline(asset: AssetConfig, timespan: str = "1y") -> pd.DataFrame:
    """Fetch GDELT 2.0 daily article tone & volume timeline (100% free, no key)."""
    query = " OR ".join(f'"{kw}"' for kw in asset.keywords[:4])
    url = "https://api.gdeltproject.org/api/v2/doc/doc"
    try:
        resp_tone = requests.get(
            url,
            params={"query": query, "mode": "timelinetone", "timespan": timespan, "format": "json"},
            timeout=20,
        )
        resp_vol = requests.get(
            url,
            params={
                "query": query,
                "mode": "timelinevolraw",
                "timespan": timespan,
                "format": "json",
            },
            timeout=20,
        )
        if resp_tone.status_code != 200 or resp_vol.status_code != 200:
            return pd.DataFrame()

        tone_series = resp_tone.json().get("timeline", [{}])[0].get("data", [])
        vol_series = resp_vol.json().get("timeline", [{}])[0].get("data", [])

        df_tone = pd.DataFrame(tone_series)
        df_vol = pd.DataFrame(vol_series)
        if df_tone.empty:
            return pd.DataFrame()

        df_tone["obs_date"] = pd.to_datetime(
            df_tone["date"], format="%Y%m%dT%H%M%SZ", errors="coerce"
        ).dt.date
        df_tone["avg_tone"] = pd.to_numeric(df_tone["value"], errors="coerce").fillna(0.0)

        if not df_vol.empty:
            df_vol["obs_date"] = pd.to_datetime(
                df_vol["date"], format="%Y%m%dT%H%M%SZ", errors="coerce"
            ).dt.date
            df_vol["article_volume"] = pd.to_numeric(df_vol["value"], errors="coerce").fillna(0.0)
            merged = pd.merge(
                df_tone[["obs_date", "avg_tone"]],
                df_vol[["obs_date", "article_volume"]],
                on="obs_date",
                how="left",
            )
        else:
            merged = df_tone[["obs_date", "avg_tone"]].copy()
            merged["article_volume"] = 1.0

        merged = merged.dropna(subset=["obs_date"]).groupby("obs_date", as_index=False).mean()
        return merged.fillna(0.0)
    except Exception as exc:
        logger.warning("GDELT timeline fetch failed for %s: %s", asset.id, exc)
        return pd.DataFrame()


def upsert_gdelt_signals(session: Session, asset_id: str, df: pd.DataFrame) -> int:
    if df.empty:
        return 0
    dialect = session.bind.dialect.name if session.bind else "sqlite"
    rows_written = 0
    for rec in df.to_dict(orient="records"):
        payload = {
            "asset_id": asset_id,
            "obs_date": rec["obs_date"],
            "article_volume": float(rec["article_volume"]),
            "avg_tone": float(rec["avg_tone"]),
        }
        if dialect == "sqlite":
            stmt = sqlite_insert(GdeltDailySignal).values(**payload)
            stmt = stmt.on_conflict_do_update(
                index_elements=["asset_id", "obs_date"],
                set_={
                    "article_volume": stmt.excluded.article_volume,
                    "avg_tone": stmt.excluded.avg_tone,
                },
            )
            session.execute(stmt)
        else:
            existing = (
                session.query(GdeltDailySignal)
                .filter_by(asset_id=asset_id, obs_date=payload["obs_date"])
                .one_or_none()
            )
            if existing:
                existing.article_volume = payload["article_volume"]
                existing.avg_tone = payload["avg_tone"]
            else:
                session.add(GdeltDailySignal(**payload))
        rows_written += 1
    return rows_written


def fetch_rss_headlines(asset: AssetConfig, max_items: int = 25) -> list[dict[str, str]]:
    """Fetch live RSS headlines from Google News RSS + GDELT Doc artlist (100% free)."""
    articles: list[dict[str, str]] = []

    for q in asset.rss_queries:
        rss_url = f"https://news.google.com/rss/search?q={quote_plus(q)}&hl=en-US&gl=US&ceid=US:en"
        try:
            feed = feedparser.parse(rss_url)
            for entry in feed.entries[:max_items]:
                title = getattr(entry, "title", "").strip()
                link = getattr(entry, "link", "").strip()
                source_title = getattr(getattr(entry, "source", None), "title", "Google News RSS")
                pub_raw = getattr(entry, "published", "")
                try:
                    pub_dt = parsedate_to_datetime(pub_raw).astimezone(UTC).replace(tzinfo=None)
                except Exception:
                    pub_dt = datetime.utcnow()
                if title and link:
                    articles.append(
                        {
                            "title": title,
                            "source_name": source_title or "RSS",
                            "source_url": link,
                            "url_hash": url_hash(link),
                            "published_at": pub_dt.isoformat(),
                        }
                    )
        except Exception as exc:
            logger.warning("RSS fetch failed for query '%s': %s", q, exc)

    # Also pull recent GDELT articles for broader global coverage
    try:
        gdelt_q = " OR ".join(f'"{kw}"' for kw in asset.keywords[:3])
        resp = requests.get(
            "https://api.gdeltproject.org/api/v2/doc/doc",
            params={"query": gdelt_q, "mode": "artlist", "maxrecords": 15, "format": "json"},
            timeout=15,
        )
        if resp.status_code == 200:
            for art in resp.json().get("articles", []):
                title = (art.get("title") or "").strip()
                link = (art.get("url") or "").strip()
                domain = (art.get("domain") or "GDELT").strip()
                seendate = art.get("seendate", "")
                try:
                    pub_dt = datetime.strptime(seendate, "%Y%m%dT%H%M%SZ")
                except Exception:
                    pub_dt = datetime.utcnow()
                if title and link:
                    articles.append(
                        {
                            "title": title,
                            "source_name": domain,
                            "source_url": link,
                            "url_hash": url_hash(link),
                            "published_at": pub_dt.isoformat(),
                        }
                    )
    except Exception as exc:
        logger.warning("GDELT artlist fetch failed for %s: %s", asset.id, exc)

    return deduplicate_headlines(articles)[:max_items]


def deduplicate_headlines(
    articles: list[dict[str, str]], threshold: float = 0.72
) -> list[dict[str, str]]:
    """Deduplicate headlines using exact URL hash + TF-IDF cosine similarity."""
    seen_hashes: set[str] = set()
    unique_by_url: list[dict[str, str]] = []
    for art in articles:
        if art["url_hash"] not in seen_hashes:
            seen_hashes.add(art["url_hash"])
            unique_by_url.append(art)

    if len(unique_by_url) <= 1:
        return unique_by_url

    titles = [a["title"] for a in unique_by_url]
    vectorizer = TfidfVectorizer(stop_words="english")
    tfidf = vectorizer.fit_transform(titles)
    sim_matrix = cosine_similarity(tfidf)

    kept_indices: list[int] = []
    for idx in range(len(unique_by_url)):
        is_dup = any(sim_matrix[idx, prev] >= threshold for prev in kept_indices)
        if not is_dup:
            kept_indices.append(idx)

    return [unique_by_url[i] for i in kept_indices]
