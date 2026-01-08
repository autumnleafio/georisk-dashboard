from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

# GDELT 2.1 DOC API (no API key required)
GDELT_BASE = "https://api.gdeltproject.org/api/v2/doc/doc"
USER_AGENT = "georisk-dashboard-dev/0.1"

# Reuse the World Bank country list so we can cover the world (ISO2 + ISO3 + name)
from src.curated.loaders.worldbank import _list_all_countries  # type: ignore


def _gdelt_url(params: Dict[str, str]) -> str:
    return f"{GDELT_BASE}?{urlencode(params)}"


def _as_of_range_utc(as_of: str, days: int) -> Tuple[str, str]:
    """
    Build UTC start/end datetime strings in GDELT format: YYYYMMDDHHMMSS.
    """
    end_dt = (
        datetime.strptime(as_of, "%Y-%m-%d")
        .replace(tzinfo=timezone.utc)
        + timedelta(days=1)
        - timedelta(seconds=1)
    )
    start_dt = end_dt - timedelta(days=days)

    def fmt(dt: datetime) -> str:
        return dt.strftime("%Y%m%d%H%M%S")

    return fmt(start_dt), fmt(end_dt)


def _read_url_text(url: str) -> str:
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=60) as r:
        raw = r.read()
    return raw.decode("utf-8", errors="replace")


def _http_get_json_with_retry(url: str, retries: int = 4) -> Any:
    """
    Fetch JSON with retry/backoff.
    - Retries on 429/5xx and transient network/parse errors.
    - Handles non-JSON / empty responses defensively.
    """
    backoff = 1.0
    last_err: Exception | None = None

    for _attempt in range(1, retries + 1):
        try:
            text = _read_url_text(url).strip()
            if not text:
                raise ValueError("Empty response body")
            if not (text.startswith("{") or text.startswith("[")):
                snippet = text[:200].replace("\n", "\\n")
                raise ValueError(f"Non-JSON response (snippet): {snippet}")
            return json.loads(text)

        except HTTPError as e:
            last_err = e
            code = getattr(e, "code", None)
            if code in (429, 500, 502, 503, 504):
                time.sleep(backoff)
                backoff = min(backoff * 2.0, 10.0)
                continue
            raise

        except (URLError, TimeoutError, json.JSONDecodeError, ValueError) as e:
            last_err = e
            time.sleep(backoff)
            backoff = min(backoff * 2.0, 10.0)
            continue

    raise RuntimeError(f"GDELT request failed after {retries} attempts: {last_err}")


def _timeline_total(payload: Any) -> Optional[float]:
    """
    Extract total volume from a timeline response.
    Expected shape: {"timeline":[{"date":"...","value":N}, ...], ...}
    """
    if not isinstance(payload, dict):
        return None
    tl = payload.get("timeline")
    if not isinstance(tl, list):
        return None

    total = 0.0
    hit = False
    for row in tl:
        if not isinstance(row, dict):
            continue
        v = row.get("value")
        try:
            fv = float(v)
        except (TypeError, ValueError):
            continue
        total += fv
        hit = True

    return total if hit else None


def _normalize_0_100(x: float, mn: float, mx: float) -> float:
    if mx <= mn:
        return 50.0
    return max(0.0, min(100.0, (x - mn) / (mx - mn) * 100.0))


def _fetch_timelinevol_for_iso2(
    *,
    iso2: str,
    as_of: str,
    raw_dir: Path,
    start_dt: str,
    end_dt: str,
) -> Optional[float]:
    """
    Fetch timeline volume for one country (ISO2).
    Returns None if the request fails or yields no usable data.
    """
    cache_json = raw_dir / f"gdelt_event_timelinevol_{as_of}_{iso2}.json"
    cache_err = raw_dir / f"gdelt_event_timelinevol_{as_of}_{iso2}.error.txt"

    # Use cache if available (helps repeat runs)
    if cache_json.exists():
        try:
            payload = json.loads(cache_json.read_text(encoding="utf-8"))
            return _timeline_total(payload)
        except Exception:
            pass

    # GDELT supports sourceCountry:JP style queries (ISO2 recommended)
    url = _gdelt_url(
        {
            "query": f"sourceCountry:{iso2}",
            "mode": "timelinevol",
            "format": "json",
            "startdatetime": start_dt,
            "enddatetime": end_dt,
        }
    )

    try:
        payload = _http_get_json_with_retry(url, retries=4)
        cache_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return _timeline_total(payload)
    except Exception as e:
        cache_err.write_text(f"{type(e).__name__}: {e}\nURL: {url}\n", encoding="utf-8")
        return None


def load_event(as_of: str, raw_dir: Path) -> Dict[str, float]:
    """
    Event loader (GDELT).

    Contract:
      - Return ISO3 -> event_score (0..100) ONLY for countries we successfully fetched.
      - If a country could not be fetched, it must be omitted from the dict.
        (This makes coverage_event accurate in build.py: iso3 in event_by_iso3)
    """
    raw_dir.mkdir(parents=True, exist_ok=True)

    window_days = int((os.getenv("GDELT_WINDOW_DAYS") or "7").strip())
    throttle_s = float((os.getenv("GDELT_THROTTLE_SEC") or "0.15").strip())
    max_countries = int((os.getenv("GDELT_MAX_COUNTRIES") or "0").strip())  # 0 = no limit

    countries_all = _list_all_countries(raw_dir=raw_dir, as_of=as_of)
    if max_countries > 0:
        countries_all = countries_all[:max_countries]

    start_dt, end_dt = _as_of_range_utc(as_of, days=window_days)

    # 1) Fetch raw volumes for countries we could successfully query
    vol_by_iso3: Dict[str, float] = {}
    volumes: list[float] = []

    for c in countries_all:
        vol = _fetch_timelinevol_for_iso2(
            iso2=c.iso2,
            as_of=as_of,
            raw_dir=raw_dir,
            start_dt=start_dt,
            end_dt=end_dt,
        )
        if vol is not None:
            vol_by_iso3[c.iso3] = float(vol)
            volumes.append(float(vol))

        # Avoid hammering the public endpoint
        time.sleep(throttle_s)

    if not volumes:
        return {}

    mn = float(min(volumes))
    mx = float(max(volumes))

    # 2) Normalize volumes into 0..100 score
    out: Dict[str, float] = {}
    for iso3, vol in vol_by_iso3.items():
        out[iso3] = float(round(_normalize_0_100(vol, mn, mx), 1))

    return out
