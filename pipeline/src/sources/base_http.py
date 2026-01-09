from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Tuple


def _api_base() -> str:
    """
    External API base URL for the pipeline.
    Example: https://example.com/api
    """
    return os.environ.get("EXTERNAL_API_BASE", "").rstrip("/")


def _api_token() -> str:
    """
    Optional Bearer token for the external API.
    """
    return os.environ.get("EXTERNAL_API_TOKEN", "")


def _timeout_seconds() -> float:
    """
    Request timeout (seconds).
    """
    v = os.environ.get("EXTERNAL_API_TIMEOUT", "10")
    try:
        return float(v)
    except ValueError:
        return 10.0


def _retries() -> int:
    """
    Number of retries for transient failures.
    """
    v = os.environ.get("EXTERNAL_API_RETRIES", "2")
    try:
        return max(0, int(v))
    except ValueError:
        return 2


def _get_json(url: str, timeout: float, token: str, retries: int) -> object:
    """
    Fetch JSON via HTTP GET with small retry/backoff.
    Uses stdlib urllib to avoid adding dependencies.
    """
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    last_err: Optional[Exception] = None

    for attempt in range(retries + 1):
        req = urllib.request.Request(url=url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read().decode("utf-8")
                return json.loads(body)
        except (
            urllib.error.HTTPError,
            urllib.error.URLError,
            TimeoutError,
            json.JSONDecodeError,
        ) as e:
            last_err = e
            # Basic exponential backoff for transient issues.
            if attempt < retries:
                time.sleep(0.5 * (2 ** attempt))
                continue
            break

    raise RuntimeError(f"Failed to fetch JSON: {url} ({last_err})")


def _validate_country_row(row: Dict[str, object]) -> Tuple[str, str, float, float]:
    """
    Validate and normalize a country row.
    Expected keys: iso3, name, risk_score, confidence
    """
    iso3 = str(row.get("iso3", "")).strip().upper()
    name = str(row.get("name", "")).strip()

    if not iso3 or len(iso3) != 3:
        raise ValueError(f"Invalid iso3: {row.get('iso3')}")
    if not name:
        raise ValueError(f"Invalid name for {iso3}")

    risk_score = float(row.get("risk_score", 0.0))
    confidence = float(row.get("confidence", 0.0))
    return iso3, name, risk_score, confidence


def load_base(as_of: str, raw_dir: Path) -> List[Dict[str, object]]:
    """
    Load base country scores from an external API.

    External API contract (minimal):
      - GET {EXTERNAL_API_BASE}/countries?as_of=YYYY-MM-DD
        returns: [{"iso3":"JPN","name":"Japan","risk_score":28.4,"confidence":0.9}, ...]

    Note:
      - raw_dir is unused here, but kept for interface compatibility.
    """
    base = _api_base()
    if not base:
        raise RuntimeError("EXTERNAL_API_BASE is not set")

    token = _api_token()
    timeout = _timeout_seconds()
    retries = _retries()

    url = f"{base}/countries?as_of={as_of}"
    data = _get_json(url=url, timeout=timeout, token=token, retries=retries)

    if not isinstance(data, list):
        raise RuntimeError("External API /countries must return a JSON array")

    out: List[Dict[str, object]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        iso3, name, risk_score, confidence = _validate_country_row(item)
        out.append(
            {
                "iso3": iso3,
                "name": name,
                "risk_score": risk_score,
                "confidence": confidence,
            }
        )

    return out
