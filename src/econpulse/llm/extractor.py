from __future__ import annotations

import json
import logging
import re
from datetime import datetime

from sqlalchemy.orm import Session

from econpulse.config import AssetConfig
from econpulse.db.models import NewsEvent
from econpulse.llm.client import FreeLLMRouter
from econpulse.schemas import BatchedNewsExtraction, EventType, ExtractedNewsSignal

logger = logging.getLogger(__name__)

_SUPPLY_UP_KW = {
    "disruption",
    "strike",
    "blockade",
    "embargo",
    "sanction",
    "shortage",
    "cut",
    "opec cut",
    "attack",
    "pipeline",
    "closure",
    "halt",
    "export ban",
    "war",
    "conflict",
}
_WEATHER_KW = {"drought", "flood", "freeze", "frost", "heatwave", "el nino", "storm", "hurricane"}
_POLICY_KW = {"tariff", "rate hike", "ecb", "fed", "subsidy", "tax", "ban", "quota", "central bank"}
_DEMAND_UP_KW = {"surge", "rally", "stimulus", "rebound", "tight supply", "stockpile"}
_BEARISH_KW = {
    "glut",
    "surplus",
    "bumper",
    "recession",
    "slump",
    "drop",
    "fall",
    "plunge",
    "oversupply",
    "weak demand",
    "ceasefire",
    "record harvest",
    "output rise",
}


def heuristic_score_headline(idx: int, title: str) -> ExtractedNewsSignal:
    """Zero-cost deterministic fallback when no LLM API key is configured."""
    lower = title.lower()
    event_type: EventType = "macro_neutral"
    direction = 0.0
    magnitude = 0.25

    if any(k in lower for k in _WEATHER_KW):
        event_type = "weather_shock"
        direction = 0.55
        magnitude = 0.60
    elif any(k in lower for k in _SUPPLY_UP_KW):
        event_type = "supply_disruption"
        direction = 0.70
        magnitude = 0.70
    elif any(k in lower for k in _POLICY_KW):
        event_type = "policy_tariff"
        direction = 0.20
        magnitude = 0.50
    elif any(k in lower for k in _DEMAND_UP_KW):
        event_type = "demand_surge"
        direction = 0.55
        magnitude = 0.55

    if any(k in lower for k in _BEARISH_KW):
        direction = -0.60 if direction <= 0 else -0.25
        magnitude = max(magnitude, 0.55)

    return ExtractedNewsSignal(
        headline_index=idx,
        event_type=event_type,
        direction=max(-1.0, min(1.0, direction)),
        magnitude=max(0.0, min(1.0, magnitude)),
        confidence=0.62,
        summary=title[:240],
    )


def score_and_store_headlines(
    session: Session,
    asset: AssetConfig,
    articles: list[dict[str, str]],
) -> tuple[int, str]:
    """Filter out already-cached URLs, batch remaining headlines into 1 LLM call, and store."""
    if not articles:
        return 0, "none"

    existing_hashes = {
        row[0]
        for row in session.query(NewsEvent.url_hash).filter(NewsEvent.asset_id == asset.id).all()
    }
    unseen = [art for art in articles if art["url_hash"] not in existing_hashes]
    if not unseen:
        return 0, "cached"

    batch = unseen[:25]
    router = FreeLLMRouter()
    provider_used = "heuristic"
    signals_by_idx: dict[int, ExtractedNewsSignal] = {}

    if router.available_providers():
        numbered = "\n".join(f"[{i}] {art['title']}" for i, art in enumerate(batch))
        sys_prompt = (
            "You are a quantitative commodity & macro risk analyst. "
            "Classify each headline into strict JSON matching: "
            '{"signals": [{"headline_index": int, "event_type": '
            '"supply_disruption"|"policy_tariff"|"weather_shock"|"currency_crisis"|"demand_surge"|"macro_neutral", '
            '"direction": float (-1.0 bearish price drop to +1.0 bullish price spike), '
            '"magnitude": float (0.0 to 1.0), "confidence": float (0.0 to 1.0), '
            '"summary": "concise 1-sentence impact note"}]}. Return ONLY valid JSON.'
        )
        usr_prompt = f"Asset: {asset.name} ({asset.symbol}, {asset.region})\nHeadlines:\n{numbered}"
        try:
            raw_text, provider_used = router.complete(sys_prompt, usr_prompt, json_mode=True)
            cleaned = re.sub(r"^```json\s*|\s*```$", "", raw_text.strip(), flags=re.MULTILINE)
            parsed = BatchedNewsExtraction.model_validate(json.loads(cleaned))
            signals_by_idx = {s.headline_index: s for s in parsed.signals}
        except Exception as exc:
            logger.warning(
                "LLM batch extraction failed for %s (%s); using heuristic fallback.", asset.id, exc
            )
            provider_used = "heuristic"

    stored = 0
    for idx, art in enumerate(batch):
        sig = signals_by_idx.get(idx) or heuristic_score_headline(idx, art["title"])
        try:
            pub_dt = datetime.fromisoformat(art["published_at"])
        except Exception:
            pub_dt = datetime.utcnow()

        session.add(
            NewsEvent(
                asset_id=asset.id,
                url_hash=art["url_hash"],
                title=art["title"][:500],
                source_name=art["source_name"][:120],
                source_url=art["source_url"][:1000],
                published_at=pub_dt,
                event_type=sig.event_type,
                direction=sig.direction,
                magnitude=sig.magnitude,
                confidence=sig.confidence,
                summary=sig.summary[:280],
                provider=provider_used,
            )
        )
        stored += 1

    return stored, provider_used
