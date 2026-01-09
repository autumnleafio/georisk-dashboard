from __future__ import annotations

import json
import re
import time
from datetime import datetime, timedelta
from http.cookiejar import CookieJar
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener, urlopen

import os

from src.curated.config import get_float, get_int, get_section, get_str
from src.curated.loaders.worldbank import _list_all_countries  # type: ignore

ACLED_BASE = "https://acleddata.com/api/acled/read"
USER_AGENT = "georisk-dashboard-dev/0.1"


def _acled_url(params: Dict[str, str]) -> str:
    return f"{ACLED_BASE}?{urlencode(params)}"


def _as_of_range_ymd(as_of: str, days: int) -> Tuple[str, str]:
    """
    Build YYYY-MM-DD date range for ACLED.
    """
    end_dt = datetime.strptime(as_of, "%Y-%m-%d").date()
    start_dt = end_dt - timedelta(days=max(0, days - 1))
    return start_dt.isoformat(), end_dt.isoformat()


def _read_url_text(
    url_or_req,
    opener=None,
    headers: Optional[Dict[str, str]] = None,
) -> str:
    if isinstance(url_or_req, Request):
        req = url_or_req
    else:
        base_headers = {"User-Agent": USER_AGENT}
        if headers:
            base_headers.update(headers)
        req = Request(str(url_or_req), headers=base_headers)
    if opener is None:
        resp = urlopen(req, timeout=60)
    else:
        resp = opener.open(req, timeout=60)
    with resp as r:
        raw = r.read()
    return raw.decode("utf-8", errors="replace")


def _http_get_json_with_retry(
    url: str,
    retries: int = 4,
    opener=None,
    headers: Optional[Dict[str, str]] = None,
) -> Any:
    backoff = 1.0
    last_err: Exception | None = None

    for _attempt in range(1, retries + 1):
        try:
            text = _read_url_text(url, opener=opener, headers=headers).strip()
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

    raise RuntimeError(f"ACLED request failed after {retries} attempts: {last_err}")


def _normalize_0_100(x: float, mn: float, mx: float) -> float:
    if mx <= mn:
        return 50.0
    return max(0.0, min(100.0, (x - mn) / (mx - mn) * 100.0))


def _name_key(name: str) -> str:
    """
    Normalize country names for rough matching.
    """
    s = name.strip().upper()
    s = s.replace("&", "AND")
    s = re.sub(r"[^A-Z0-9 ]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _build_name_index(raw_dir: Path, as_of: str) -> Dict[str, str]:
    """
    Map normalized country names to ISO3 codes.
    """
    countries_all = _list_all_countries(raw_dir=raw_dir, as_of=as_of)
    idx: Dict[str, str] = {}
    for c in countries_all:
        idx[_name_key(c.name)] = c.iso3
    return idx


def _login_cookie_opener(email: str, password: str) -> Tuple[Any, Optional[str]]:
    """
    Login to ACLED with email/password and return an opener that carries cookies.
    """
    jar = CookieJar()
    opener = build_opener(HTTPCookieProcessor(jar))

    payload = json.dumps({"name": email, "pass": password}).encode("utf-8")
    req = Request(
        "https://acleddata.com/user/login?_format=json",
        data=payload,
        headers={"User-Agent": USER_AGENT, "Content-Type": "application/json"},
        method="POST",
    )
    text = _read_url_text(req, opener=opener)
    try:
        resp = json.loads(text)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"ACLED login failed: invalid JSON ({e})")

    if not isinstance(resp, dict) or "current_user" not in resp:
        raise RuntimeError("ACLED login failed: unexpected response")

    csrf = resp.get("csrf_token") if isinstance(resp, dict) else None
    return opener, csrf if isinstance(csrf, str) else None


def _strip_env(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    v = value.strip()
    if len(v) >= 2 and ((v[0] == v[-1]) and v[0] in ("'", '"')):
        v = v[1:-1].strip()
    return v


def load_event(as_of: str, raw_dir: Path) -> Dict[str, float]:
    """
    ACLED event loader (country-level event counts).

    Returns:
      { ISO3 -> event_score_0_100 }

    Requires config:
      {
        "acled": {
          "api_key": "...",
          "email": "...",
          "window_days": 30
        }
      }
    """
    raw_dir.mkdir(parents=True, exist_ok=True)

    auth_mode = get_str("acled", "auth_mode", "cookie").lower()
    email = _strip_env(os.getenv("ACLED_EMAIL") or get_str("acled", "email"))
    password = _strip_env(os.getenv("ACLED_PASSWORD") or get_str("acled", "password"))
    token = _strip_env(
        os.getenv("ACLED_OAUTH_TOKEN") or get_str("acled", "oauth_token")
    )

    window_days = get_int("acled", "window_days", 30)
    throttle_s = get_float("acled", "throttle_sec", 0.2)
    event_date_where = get_str("acled", "event_date_where", "BETWEEN")

    start_dt, end_dt = _as_of_range_ymd(as_of, days=window_days)

    params: Dict[str, str] = {
        "event_date": f"{start_dt}|{end_dt}",
        "event_date_where": event_date_where,
        "groupby": "country",
        "_format": "json",
    }

    url = _acled_url(params)
    cache_json = raw_dir / f"acled_event_{as_of}.json"
    cache_err = raw_dir / f"acled_event_{as_of}.error.txt"

    opener = None
    csrf_token: Optional[str] = None
    headers = {"Accept": "application/json"}

    if auth_mode == "cookie":
        if not email or not password:
            return {}
        try:
            opener, csrf_token = _login_cookie_opener(email=email, password=password)
        except Exception as e:
            cache_err.write_text(f"{type(e).__name__}: {e}\n", encoding="utf-8")
            return {}
        if csrf_token:
            headers["X-CSRF-Token"] = csrf_token
    elif auth_mode == "oauth":
        if not token:
            return {}
        headers["Authorization"] = f"Bearer {token}"
    else:
        return {}

    if cache_json.exists():
        payload = json.loads(cache_json.read_text(encoding="utf-8"))
    else:
        try:
            payload = _http_get_json_with_retry(
                url,
                retries=4,
                opener=opener,
                headers=headers,
            )
            cache_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except Exception as e:
            cache_err.write_text(
                f"{type(e).__name__}: {e}\nURL: {url}\n",
                encoding="utf-8",
            )
            return {}

    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, list):
        return {}

    name_idx = _build_name_index(raw_dir=raw_dir, as_of=as_of)
    overrides = get_section("acled").get("name_overrides")
    overrides = overrides if isinstance(overrides, dict) else {}

    counts_by_iso3: Dict[str, float] = {}
    for row in data:
        if not isinstance(row, dict):
            continue
        country = row.get("country")
        if not isinstance(country, str) or not country.strip():
            continue
        key = _name_key(country)
        iso3 = overrides.get(country) or overrides.get(key)
        if not iso3:
            iso3 = name_idx.get(key)
        if not isinstance(iso3, str) or len(iso3) != 3:
            continue
        try:
            cnt = float(row.get("count") or 0)
        except (TypeError, ValueError):
            continue
        counts_by_iso3[iso3] = counts_by_iso3.get(iso3, 0.0) + cnt

    time.sleep(throttle_s)

    values = list(counts_by_iso3.values())
    if values:
        mn = float(min(values))
        mx = float(max(values))
    else:
        mn, mx = 0.0, 1.0

    out: Dict[str, float] = {}
    for iso3, v in counts_by_iso3.items():
        out[iso3] = float(round(_normalize_0_100(float(v), mn, mx), 1))

    return out
