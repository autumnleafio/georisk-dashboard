from __future__ import annotations

import json
import math
import os
import re
import time
from datetime import date, datetime, timedelta
from http.client import IncompleteRead
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen

from src.curated.config import get_float, get_int, get_section, get_str
from src.curated.loaders.worldbank import _list_all_countries  # type: ignore

UCDP_BASE = "https://ucdpapi.pcr.uu.se/api"
USER_AGENT = "georisk-dashboard-dev/0.1"

# Normalized name aliases (UCDP -> World Bank).
DEFAULT_NAME_ALIASES: Dict[str, str] = {
    "bahamas": "bahamas, the",
    "bolivia": "bolivia",
    "brunei": "brunei darussalam",
    "cape verde": "cabo verde",
    "cote d ivoire": "cote d'ivoire",
    "czech republic": "czechia",
    "democratic republic of the congo": "congo, dem. rep.",
    "egypt": "egypt, arab rep.",
    "gambia": "gambia, the",
    "iran": "iran, islamic rep.",
    "korea north": "korea, dem. people's rep.",
    "korea south": "korea, rep.",
    "laos": "lao pdr",
    "micronesia": "micronesia, fed. sts.",
    "palestine": "west bank and gaza",
    "republic of the congo": "congo, rep.",
    "russia": "russian federation",
    "syria": "syrian arab republic",
    "tanzania": "tanzania, united republic of",
    "united states of america": "united states",
    "venezuela": "venezuela, rb",
    "vietnam": "viet nam",
    "yemen": "yemen, rep.",
}


def _ucdp_url(resource: str, version: str, params: Dict[str, str]) -> str:
    return f"{UCDP_BASE}/{resource}/{version}?{urlencode(params)}"


def _as_of_range(as_of: str, days: int) -> Tuple[str, str]:
    """
    Return YYYY-MM-DD start/end for UCDP StartDate/EndDate filters.
    """
    end_dt = datetime.strptime(as_of, "%Y-%m-%d").date()
    days = max(1, int(days))
    start_dt = end_dt - timedelta(days=days - 1)

    start_override = get_str("ucdp", "window_start", "").strip()
    end_override = get_str("ucdp", "window_end", "").strip()

    if start_override:
        start_dt = _parse_date(start_override, start_dt)
    if end_override:
        end_dt = _parse_date(end_override, end_dt)

    if start_dt > end_dt:
        start_dt, end_dt = end_dt, start_dt

    return start_dt.strftime("%Y-%m-%d"), end_dt.strftime("%Y-%m-%d")


def _parse_date(value: str, fallback: date) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return fallback


def _has_data_since(start_date: date, resource: str, version: str, token: str) -> bool:
    params: Dict[str, str] = {
        "pagesize": "1",
        "StartDate": start_date.isoformat(),
        "EndDate": "2100-01-01",
    }
    if token:
        params["token"] = token
    url = _ucdp_url(resource, version, params)
    payload = _http_get_json_with_retry(url, retries=3)
    total = payload.get("TotalCount") if isinstance(payload, dict) else 0
    try:
        return int(total) > 0
    except (TypeError, ValueError):
        return False


def resolve_latest_date_end() -> str:
    """
    Find the latest date_end that returns any UCDP events (binary search).
    """
    resource = get_str("ucdp", "resource", "gedevents").strip() or "gedevents"
    version = get_str("ucdp", "version", "25.1").strip() or "25.1"
    token = os.getenv("UCDP_TOKEN") or os.getenv("UCDP_API_KEY") or ""

    default_start = date(1989, 1, 1)
    start_raw = get_str("ucdp", "latest_search_start", default_start.isoformat())
    lo = _parse_date(start_raw, default_start)
    hi = date.today()

    if lo > hi:
        lo, hi = default_start, hi

    while lo < hi:
        mid = lo + timedelta(days=(hi - lo).days // 2 + 1)
        if _has_data_since(mid, resource, version, token):
            lo = mid
        else:
            hi = mid - timedelta(days=1)

    return lo.isoformat()


def _read_json(url: str) -> Any:
    req = Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"},
    )
    with urlopen(req, timeout=60) as r:
        raw = r.read()
    return json.loads(raw.decode("utf-8"))


def _http_get_json_with_retry(url: str, retries: int = 4) -> Any:
    backoff = 1.0
    last_err: Exception | None = None

    for _attempt in range(1, retries + 1):
        try:
            return _read_json(url)
        except HTTPError as e:
            last_err = e
            code = getattr(e, "code", None)
            if code in (429, 500, 502, 503, 504):
                time.sleep(backoff)
                backoff = min(backoff * 2.0, 10.0)
                continue
            raise
        except (URLError, TimeoutError, json.JSONDecodeError, IncompleteRead) as e:
            last_err = e
            time.sleep(backoff)
            backoff = min(backoff * 2.0, 10.0)
            continue

    raise RuntimeError(f"UCDP request failed after {retries} attempts: {last_err}")


def _normalize_name(name: str) -> str:
    name = name.lower()
    name = re.sub(r"\(.*?\)", "", name)
    name = re.sub(r"[^a-z0-9]+", " ", name)
    return re.sub(r"\s+", " ", name).strip()


def _load_name_aliases() -> Dict[str, str]:
    aliases = dict(DEFAULT_NAME_ALIASES)
    sec = get_section("ucdp")
    raw = sec.get("name_aliases") if isinstance(sec, dict) else None
    if isinstance(raw, dict):
        for k, v in raw.items():
            k_norm = _normalize_name(str(k))
            v_str = str(v).strip()
            if not k_norm or not v_str:
                continue
            aliases[k_norm] = v_str
    return aliases


def _load_type_weights() -> Dict[int, float]:
    sec = get_section("ucdp")
    raw = sec.get("type_weights") if isinstance(sec, dict) else None
    out: Dict[int, float] = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            try:
                kk = int(k)
            except (TypeError, ValueError):
                continue
            try:
                out[kk] = float(v)
            except (TypeError, ValueError):
                continue
    if not out:
        out = {1: 1.0, 2: 0.8, 3: 0.6}
    return out


def _pick_fatalities(item: Dict[str, Any], mode: str) -> float:
    key = mode.strip().lower()
    if key not in ("best", "low", "high"):
        key = "best"
    raw = item.get(key)
    try:
        return float(raw)
    except (TypeError, ValueError):
        return 0.0


def _resolve_iso3(
    country_name: str,
    name_to_iso3: Dict[str, str],
    aliases: Dict[str, str],
) -> Optional[str]:
    key = _normalize_name(country_name)
    if not key:
        return None
    if key in name_to_iso3:
        return name_to_iso3[key]

    alias = aliases.get(key)
    if not alias:
        return None

    alias = alias.strip()
    if len(alias) == 3 and alias.isalpha():
        return alias.upper()

    alias_norm = _normalize_name(alias)
    return name_to_iso3.get(alias_norm)


def _extract_next_page(payload: Any) -> Optional[int]:
    if not isinstance(payload, dict):
        return None
    next_url = payload.get("NextPageUrl")
    if not isinstance(next_url, str) or not next_url:
        return None
    parsed = urlparse(next_url)
    qs = parse_qs(parsed.query)
    page_vals = qs.get("page")
    if not page_vals:
        return None
    try:
        return int(page_vals[0])
    except (TypeError, ValueError):
        return None


def _normalize_0_100(x: float, mn: float, mx: float) -> float:
    if mx <= mn:
        return 50.0
    return max(0.0, min(100.0, (x - mn) / (mx - mn) * 100.0))


def _first_value(value: object, sep: str) -> str:
    if not isinstance(value, str):
        return ""
    head = value.split(sep)[0].strip()
    return head


def load_event(as_of: str, raw_dir: Path) -> Dict[str, Dict[str, Any]]:
    """
    UCDP GED loader: weighted events per country within a date window.

    Returns:
      { ISO3 -> { score, count, fatalities, type_counts, fatality_mode, fatality_scale } }
    """
    raw_dir.mkdir(parents=True, exist_ok=True)

    resource = get_str("ucdp", "resource", "gedevents").strip() or "gedevents"
    version = get_str("ucdp", "version", "25.1").strip() or "25.1"
    window_days = get_int("ucdp", "window_days", 30)
    pagesize = min(1000, max(1, get_int("ucdp", "pagesize", 1000)))
    max_pages = get_int("ucdp", "max_pages", 20)
    throttle_s = get_float("ucdp", "throttle_sec", 0.2)
    token = os.getenv("UCDP_TOKEN") or os.getenv("UCDP_API_KEY") or ""

    start_date, end_date = _as_of_range(as_of, window_days)

    params: Dict[str, str] = {
        "pagesize": str(pagesize),
        "StartDate": start_date,
        "EndDate": end_date,
    }
    if token:
        params["token"] = token

    countries_all = _list_all_countries(raw_dir=raw_dir, as_of=as_of)
    name_to_iso3 = {_normalize_name(c.name): c.iso3 for c in countries_all}
    aliases = _load_name_aliases()

    counts_by_iso3: Dict[str, float] = {}
    event_count_by_iso3: Dict[str, int] = {}
    fatality_sum_by_iso3: Dict[str, float] = {}
    type_counts_by_iso3: Dict[str, Dict[str, int]] = {}
    news_items: list[Dict[str, Any]] = []
    news_seen: set[tuple[str, str, str]] = set()
    unmatched: Dict[str, int] = {}

    fatality_mode = get_str("ucdp", "fatality_mode", "best")
    fatality_scale = max(0.0, get_float("ucdp", "fatality_scale", 0.25))
    type_weights = _load_type_weights()
    news_limit = get_int("ucdp", "news_limit", 40)

    url = _ucdp_url(resource, version, params)
    page_count = 0

    while True:
        page_label = params.get("page", "start")
        cache_json = raw_dir / f"ucdp_{resource}_{version}_{as_of}_{page_label}.json"
        cache_err = (
            raw_dir / f"ucdp_{resource}_{version}_{as_of}_{page_label}.error.txt"
        )

        try:
            payload = _http_get_json_with_retry(url, retries=4)
            cache_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except Exception as e:
            cache_err.write_text(
                f"{type(e).__name__}: {e}\nURL: {url}\n", encoding="utf-8"
            )
            break

        page_count += 1

        results = payload.get("Result") if isinstance(payload, dict) else None
        if isinstance(results, list):
            for item in results:
                if not isinstance(item, dict):
                    continue
                name = item.get("country")
                if not isinstance(name, str) or not name.strip():
                    continue
                iso3 = _resolve_iso3(name, name_to_iso3, aliases)
                if iso3:
                    type_raw = item.get("type_of_violence")
                    try:
                        type_id = int(type_raw)
                    except (TypeError, ValueError):
                        type_id = 0
                    type_weight = type_weights.get(type_id, 1.0)

                    fatalities = max(0.0, _pick_fatalities(item, fatality_mode))
                    fatality_factor = 1.0 + fatality_scale * math.log1p(fatalities)

                    weight = float(type_weight) * float(fatality_factor)
                    counts_by_iso3[iso3] = counts_by_iso3.get(iso3, 0.0) + weight

                    event_count_by_iso3[iso3] = event_count_by_iso3.get(iso3, 0) + 1
                    fatality_sum_by_iso3[iso3] = (
                        fatality_sum_by_iso3.get(iso3, 0.0) + fatalities
                    )

                    type_counts = type_counts_by_iso3.get(iso3)
                    if type_counts is None:
                        type_counts = {}
                        type_counts_by_iso3[iso3] = type_counts
                    type_counts[str(type_id)] = type_counts.get(str(type_id), 0) + 1

                    if news_limit <= 0 or len(news_items) < news_limit:
                        headline = _first_value(item.get("source_headline"), ";")
                        if not headline:
                            headline = _first_value(item.get("source_article"), ";")
                        date_val = (
                            item.get("date_end")
                            or item.get("date_start")
                            or _first_value(item.get("source_date"), ";")
                        )
                        source = _first_value(item.get("source_office"), ";")
                        if headline and isinstance(date_val, str):
                            key = (iso3, date_val, headline)
                            if key not in news_seen:
                                news_seen.add(key)
                                news_items.append(
                                    {
                                        "iso3": iso3,
                                        "country": name,
                                        "date": date_val,
                                        "headline": headline,
                                        "source": source,
                                        "type_of_violence": type_id or None,
                                    }
                                )
                else:
                    key = _normalize_name(name)
                    if key:
                        unmatched[key] = unmatched.get(key, 0) + 1

        if max_pages > 0 and page_count >= max_pages:
            break

        next_page = _extract_next_page(payload)
        if next_page is None:
            break

        params["page"] = str(next_page)
        url = _ucdp_url(resource, version, params)
        time.sleep(throttle_s)

    if unmatched:
        (raw_dir / f"ucdp_unmatched_{as_of}.txt").write_text(
            "\n".join(sorted(unmatched.keys())),
            encoding="utf-8",
        )

    values = list(counts_by_iso3.values())
    if values:
        mn = float(min(values))
        mx = float(max(values))
    else:
        mn, mx = 0.0, 1.0

    out: Dict[str, Dict[str, Any]] = {}
    for iso3, v in counts_by_iso3.items():
        score = _normalize_0_100(float(v), mn, mx)
        out[iso3] = {
            "score": float(round(score, 1)),
            "count": event_count_by_iso3.get(iso3, 0),
            "fatalities": float(round(fatality_sum_by_iso3.get(iso3, 0.0), 1)),
            "type_counts": type_counts_by_iso3.get(iso3, {}),
            "fatality_mode": fatality_mode,
            "fatality_scale": fatality_scale,
        }

    if news_items:
        news_items.sort(key=lambda x: x.get("date") or "", reverse=True)
        if news_limit > 0:
            news_items = news_items[:news_limit]
        out["_news"] = news_items

    return out
