from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.curated.config import get_section
from src.curated.country_detail import build_country_detail_v1
from src.curated.source_select import (
    select_base_loader,
    select_cyber_loader,
    select_event_loader,
)

# Default weights (used if config does not provide scoring.weights)
DEFAULT_WEIGHTS: Dict[str, float] = {"base": 0.60, "event": 0.25, "cyber": 0.15}


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _clamp_0_100(x: float) -> float:
    return max(0.0, min(100.0, float(x)))


def _safe_float(x: Any) -> Optional[float]:
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _load_weights_from_config() -> Dict[str, float]:
    """
    Load scoring.weights from config, with safe defaults.

    Expected config:
      {
        "scoring": {
          "weights": { "base": 0.60, "event": 0.25, "cyber": 0.15 }
        }
      }
    """
    scoring = get_section("scoring")
    weights = scoring.get("weights") if isinstance(scoring, dict) else None

    out = dict(DEFAULT_WEIGHTS)
    if isinstance(weights, dict):
        for k in ("base", "event", "cyber"):
            v = _safe_float(weights.get(k))
            if v is not None:
                out[k] = float(v)
    return out


def _merge_total(
    base: float,
    event: float,
    cyber: float,
    weights: Dict[str, float],
) -> float:
    return _clamp_0_100(
        weights["base"] * base + weights["event"] * event + weights["cyber"] * cyber
    )


def build_payloads(data_dir: Path, as_of: str) -> Dict[str, Any]:
    """
    Build curated outputs from selected sources.

    - Base loader returns: [{iso3,name,risk_score,confidence}]
    - Event loader returns: {iso3: event_score_0_100}
    """
    raw_dir = data_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    weights = _load_weights_from_config()

    load_base = select_base_loader()
    load_event = select_event_loader()
    load_cyber = select_cyber_loader()

    # 1) Base (structural) dataset
    base_rows: List[Dict[str, Any]] = load_base(  # type: ignore
        as_of=as_of,
        raw_dir=raw_dir,
    )

    base_by_iso3: Dict[str, Dict[str, Any]] = {}
    for r in base_rows:
        iso3 = str(r.get("iso3") or "").strip().upper()
        if len(iso3) != 3:
            continue
        base_by_iso3[iso3] = {
            "iso3": iso3,
            "name": str(r.get("name") or iso3).strip(),
            "base": _safe_float(r.get("risk_score")),
            "base_conf": _safe_float(r.get("confidence")),
            "indicators": {
                "gdp_current_usd": _safe_float(r.get("gdp_current_usd")),
                "population": _safe_float(r.get("population")),
                "gdp_per_capita": _safe_float(r.get("gdp_per_capita")),
                "gdp_year": r.get("gdp_year"),
                "population_year": r.get("population_year"),
            },
        }

    # 2) Event dataset (optional)
    event_by_iso3: Dict[str, float] = {}
    event_summary_by_iso3: Dict[str, Dict[str, Any]] = {}
    event_news: list[Dict[str, Any]] = []
    if load_event is not None:
        raw_event = load_event(as_of=as_of, raw_dir=raw_dir)  # type: ignore
        cleaned: Dict[str, float] = {}

        if isinstance(raw_event, dict):
            news = raw_event.get("_news")
            if isinstance(news, list):
                event_news = [n for n in news if isinstance(n, dict)]
            for k, v in raw_event.items():
                kk = str(k).strip().upper()
                if len(kk) != 3:
                    continue
                if isinstance(v, dict):
                    vv = _safe_float(v.get("score"))
                    if vv is None:
                        continue
                    cleaned[kk] = _clamp_0_100(vv)
                    event_summary_by_iso3[kk] = {
                        "count": _safe_float(v.get("count")),
                        "fatalities": _safe_float(v.get("fatalities")),
                        "type_counts": v.get("type_counts"),
                        "fatality_mode": v.get("fatality_mode"),
                        "fatality_scale": v.get("fatality_scale"),
                    }
                    continue

                vv = _safe_float(v)
                if vv is None:
                    continue
                cleaned[kk] = _clamp_0_100(vv)

        event_by_iso3 = cleaned

    # 3) Cyber dataset (optional)
    cyber_by_iso3: Dict[str, float] = {}
    cyber_summary_by_iso3: Dict[str, Dict[str, Any]] = {}
    if load_cyber is not None:
        raw_cyber = load_cyber(as_of=as_of, raw_dir=raw_dir)  # type: ignore
        cleaned: Dict[str, float] = {}

        if isinstance(raw_cyber, dict):
            for k, v in raw_cyber.items():
                kk = str(k).strip().upper()
                if len(kk) != 3:
                    continue
                if isinstance(v, dict):
                    vv = _safe_float(v.get("score"))
                    if vv is None:
                        continue
                    cleaned[kk] = _clamp_0_100(vv)
                    cyber_summary_by_iso3[kk] = {
                        "count": _safe_float(v.get("count")),
                        "groups": v.get("groups"),
                    }
                    continue

                vv = _safe_float(v)
                if vv is None:
                    continue
                cleaned[kk] = _clamp_0_100(vv)

        cyber_by_iso3 = cleaned

    # 4) Build final countries list (risk_score = TOTAL)
    countries: List[Dict[str, Any]] = []
    country_details: Dict[str, Any] = {}

    for iso3, b in sorted(base_by_iso3.items(), key=lambda x: x[0]):
        base_score = b["base"]
        base_conf = b["base_conf"]
        indicators = b.get("indicators") if isinstance(b, dict) else None

        if base_score is None:
            base_score = 50.0
        if base_conf is None:
            base_conf = 0.2

        event_score = float(event_by_iso3.get(iso3, 0.0))
        cyber_score = float(cyber_by_iso3.get(iso3, 0.0))

        total = _merge_total(
            float(base_score),
            float(event_score),
            float(cyber_score),
            weights,
        )

        # Minimal confidence policy:
        # - Start from base confidence
        # - If we have an event signal entry for that ISO3, add a small bump
        conf = float(base_conf)
        if iso3 in event_by_iso3:
            conf = min(1.0, conf + 0.1)
        if iso3 in cyber_by_iso3:
            conf = min(1.0, conf + 0.05)

        countries.append(
            {
                "iso3": iso3,
                "name": b["name"],
                "risk_score": float(round(total, 1)),
                "confidence": float(round(conf, 2)),
                "cyber_score": float(round(cyber_score, 1)),
                "cyber_coverage": bool(iso3 in cyber_by_iso3),
            }
        )

        country_details[iso3] = build_country_detail_v1(
            iso3=iso3,
            name=b["name"],
            risk_score=float(round(total, 1)),
            confidence=float(round(conf, 2)),
            base=float(round(float(base_score), 1)),
            event=float(round(float(event_score), 1)),
            cyber=float(round(float(cyber_score), 1)),
            weights=weights,
            coverage_base=True,
            coverage_event=(iso3 in event_by_iso3),
            coverage_cyber=(iso3 in cyber_by_iso3),
            indicators=indicators if isinstance(indicators, dict) else None,
            event_summary=event_summary_by_iso3.get(iso3),
            cyber_summary=cyber_summary_by_iso3.get(iso3),
        )

    meta = {
        "dataset_version": "dev",
        "as_of": as_of,
        "last_updated_utc": _utc_now_iso(),
        "coverage": {"start": "2025-01", "end": "2025-01"},
        "notes": [
            "This dataset is generated by the local ETL pipeline.",
            "Sources are selected by config JSON (not env vars).",
        ],
    }

    return {
        "meta": meta,
        "countries": countries,
        "country_details": country_details,
        "news": event_news,
    }
