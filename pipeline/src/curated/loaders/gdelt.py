from __future__ import annotations

import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from src.curated.config import get_float, get_int, get_list
from src.curated.loaders.worldbank import _list_all_countries  # type: ignore

# GDELT DOC 2.1 endpoint (no API key required).
GDELT_BASE = "https://api.gdeltproject.org/api/v2/doc/doc"
USER_AGENT = "georisk-dashboard-dev/0.1"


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
    """
    Fetch response as text (do not assume JSON).
    """
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=60) as r:
        raw = r.read()
    return raw.decode("utf-8", errors="replace")


def _http_get_json_with_retry(url: str, retries: int = 4) -> Any:
    """
    Fetch JSON with retry/backoff.
    Retries on 429/5xx and on transient parse errors / empty bodies.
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
    Extract total volume from a timelinevol response.
    Expected shapes:
      - {"timeline":[{"date":"...","value":N}, ...], ...}
      - {"timeline":[{"series":"Volume Intensity","data":[{"date":"...","value":N},
        ...]}], ...}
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
        if "value" in row:
            v = row.get("value")
            try:
                fv = float(v)
            except (TypeError, ValueError):
                continue
            total += fv
            hit = True
            continue

        data = row.get("data")
        if isinstance(data, list):
            for point in data:
                if not isinstance(point, dict):
                    continue
                v = point.get("value")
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


def _keywords_list() -> List[str]:
    """
    Load keywords from config.

    Read order:
      1) sources.event.keywords_or (via get_list("gdelt","keywords_or") fallback)
      2) default minimal set
      3) optional limit via gdelt.max_keywords

    """
    kws = [str(x).strip() for x in get_list("gdelt", "keywords_or")]
    kws = [k for k in kws if k]
    if not kws:
        kws = ["protest", "riot", "strike"]
    max_keywords = get_int("gdelt", "max_keywords", 8)
    if max_keywords > 0:
        kws = kws[:max_keywords]
    return kws


def _keywords_query(kws: List[str]) -> str:
    """
    Build an OR keyword query from a list.

    Output example:
      (protest OR riot OR strike)
    """
    if not kws:
        kws = ["protest", "riot", "strike"]

    def esc(term: str) -> str:
        # Wrap multi-word terms in quotes.
        if re.search(r"\s", term):
            return f'"{term}"'
        return term

    joined = " OR ".join(esc(k) for k in kws)
    return f"({joined})"


def load_base(as_of: str, raw_dir: Path) -> List[Dict[str, Any]]:
    """
    Optional base loader so BASE_SOURCE=gdelt remains usable in experiments.

    Recommended usage:
      base = worldbank, event = gdelt

    Output schema:
      - iso3, name, risk_score, confidence
    """
    raw_dir.mkdir(parents=True, exist_ok=True)

    max_countries = get_int("gdelt", "max_countries", 0)  # 0 = no limit
    countries_all = _list_all_countries(raw_dir=raw_dir, as_of=as_of)
    if max_countries > 0:
        countries_all = countries_all[:max_countries]

    return [
        {"iso3": c.iso3, "name": c.name, "risk_score": 50.0, "confidence": 0.2}
        for c in countries_all
    ]


def load_event(as_of: str, raw_dir: Path) -> Dict[str, float]:
    """
    GDELT event loader (country-level hit volume, summed over timelinevol).

    Returns:
      { ISO3 -> event_score_0_100 }

    Query strategy (minimal & conservative):
      ("<Country Name>") AND (<keywords_or>)

    This avoids relying on potentially unsupported operators and also makes it
    very unlikely to count sports victory news unless it matches the risk keywords.
    """
    raw_dir.mkdir(parents=True, exist_ok=True)

    window_days = get_int("gdelt", "window_days", 7)
    throttle_s = get_float("gdelt", "throttle_sec", 0.15)
    max_countries = get_int("gdelt", "max_countries", 0)  # 0 = no limit

    start_dt, end_dt = _as_of_range_utc(as_of, days=window_days)
    keywords = _keywords_list()
    chunk_size = get_int("gdelt", "keyword_chunk_size", 0)
    if chunk_size > 0:
        keyword_chunks = [
            keywords[i : i + chunk_size]
            for i in range(0, len(keywords), chunk_size)
        ]
    else:
        keyword_chunks = [keywords]

    countries_all = _list_all_countries(raw_dir=raw_dir, as_of=as_of)
    if max_countries > 0:
        countries_all = countries_all[:max_countries]

    vol_by_iso3: Dict[str, Optional[float]] = {}

    for c in countries_all:
        iso3 = c.iso3

        # Country-about query:
        # Use exact phrase for the country name to reduce noise.
        safe_name = c.name.replace('"', "")
        total = 0.0
        hit = False

        for idx, kw_chunk in enumerate(keyword_chunks, start=1):
            kw = _keywords_query(kw_chunk)
            q = f'("{safe_name}" OR {c.iso3}) AND {kw}'

            if len(keyword_chunks) > 1:
                cache_json = raw_dir / f"gdelt_event_{as_of}_{iso3}_chunk{idx}.json"
                cache_err = raw_dir / f"gdelt_event_{as_of}_{iso3}_chunk{idx}.error.txt"
            else:
                cache_json = raw_dir / f"gdelt_event_{as_of}_{iso3}.json"
                cache_err = raw_dir / f"gdelt_event_{as_of}_{iso3}.error.txt"

            if cache_json.exists():
                try:
                    payload = json.loads(cache_json.read_text(encoding="utf-8"))
                    v = _timeline_total(payload)
                    if isinstance(v, (int, float)):
                        total += float(v)
                        hit = True
                    continue
                except Exception:
                    pass

            url = _gdelt_url(
                {
                    "query": q,
                    "mode": "timelinevol",
                    "format": "json",
                    "startdatetime": start_dt,
                    "enddatetime": end_dt,
                }
            )

            try:
                payload = _http_get_json_with_retry(url, retries=4)
                cache_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
                v = _timeline_total(payload)
                if isinstance(v, (int, float)):
                    total += float(v)
                    hit = True
            except Exception as e:
                cache_err.write_text(
                    f"{type(e).__name__}: {e}\nURL: {url}\n",
                    encoding="utf-8",
                )

            time.sleep(throttle_s)

        vol_by_iso3[iso3] = total if hit else None

    values = [v for v in vol_by_iso3.values() if isinstance(v, (int, float))]
    if values:
        mn = float(min(values))
        mx = float(max(values))
    else:
        mn, mx = 0.0, 1.0

    out: Dict[str, float] = {}
    for iso3, v in vol_by_iso3.items():
        if v is None:
            score = 0.0
        else:
            score = _normalize_0_100(float(v), mn, mx)
        out[iso3] = float(round(score, 1))

    return out
