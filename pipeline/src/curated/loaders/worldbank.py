from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from src.curated.config import get_int

# World Bank indicator codes (v2).
INDICATORS: Dict[str, str] = {
    "gdp_current_usd": "NY.GDP.MKTP.CD",
    "population": "SP.POP.TOTL",
}

WB_BASE = "https://api.worldbank.org/v2"
USER_AGENT = "georisk-dashboard-dev/0.1"


@dataclass(frozen=True)
class CountryInfo:
    iso2: str
    iso3: str
    name: str


def _as_of_year(as_of: str) -> int:
    return int(as_of.split("-")[0])


def _http_get_json(url: str) -> Any:
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def _wb_url(path: str, params: Dict[str, str]) -> str:
    qs = urlencode(params)
    return f"{WB_BASE}{path}?{qs}"


def _extract_pages(meta: Any) -> Tuple[int, int]:
    # meta: {"page":1,"pages":...,"per_page":"...","total":...}
    if not isinstance(meta, dict):
        return (1, 1)
    page = int(meta.get("page") or 1)
    pages = int(meta.get("pages") or 1)
    return (page, pages)


def _wb_is_aggregate_or_invalid_country(item: dict) -> bool:
    """
    World Bank /country API includes "Aggregates" (regions / income groups / world
    totals).
    We want only country-like rows, so exclude aggregates and invalid entries.
    """
    region = item.get("region") or {}
    region_value = (region.get("value") or "").strip()

    if region_value == "Aggregates":
        return True

    iso3 = (item.get("id") or "").strip()
    iso2 = (item.get("iso2Code") or "").strip()
    if not iso3 or not iso2:
        return True
    if len(iso3) != 3 or len(iso2) != 2:
        return True

    return False


def _list_all_countries(raw_dir: Path, as_of: str) -> List[CountryInfo]:
    """
    Fetch ALL countries from World Bank Country API with pagination.
    """
    raw_dir.mkdir(parents=True, exist_ok=True)

    out: List[CountryInfo] = []

    page = 1
    pages = 1
    per_page = get_int("worldbank", "country_per_page", 300)

    while page <= pages:
        url = _wb_url(
            "/country",
            {
                "format": "json",
                "per_page": str(per_page),
                "page": str(page),
            },
        )
        payload = _http_get_json(url)

        # Cache each page for reproducibility/debugging.
        (raw_dir / f"worldbank_countries_{as_of}_page{page}.json").write_text(
            json.dumps(payload, indent=2),
            encoding="utf-8",
        )

        if not isinstance(payload, list) or len(payload) < 2:
            break

        meta, data = payload[0], payload[1]
        _, pages = _extract_pages(meta)

        if isinstance(data, list):
            for item in data:
                if not isinstance(item, dict):
                    continue
                if _wb_is_aggregate_or_invalid_country(item):
                    continue

                iso2 = str(item.get("iso2Code") or "").strip().upper()
                iso3 = str(item.get("id") or "").strip().upper()
                name = str(item.get("name") or "").strip()

                if len(iso2) != 2 or len(iso3) != 3 or not name:
                    continue

                out.append(CountryInfo(iso2=iso2, iso3=iso3, name=name))

        page += 1

    # Deduplicate by ISO3, keep first name.
    seen: set[str] = set()
    dedup: List[CountryInfo] = []
    for c in out:
        if c.iso3 in seen:
            continue
        seen.add(c.iso3)
        dedup.append(c)

    return dedup


def _indicator_url(
    iso3_list: List[str],
    indicator: str,
    year_from: int,
    year_to: int,
    page: int,
) -> str:
    # /country/JPN;USA/indicator/SP.POP.TOTL?format=json&date=2020:2024&per_page=...&
    # page=...
    path = f"/country/{';'.join(iso3_list)}/indicator/{indicator}"
    return _wb_url(
        path,
        {
            "format": "json",
            "per_page": "20000",
            "page": str(page),
            "date": f"{year_from}:{year_to}",
        },
    )


def _latest_value_by_iso3(payload: Any) -> Dict[str, Optional[float]]:
    """
    World Bank JSON is typically: [meta, data[]]
    Choose the latest non-null value per country.
    """
    out: Dict[str, Optional[float]] = {}
    best_year: Dict[str, int] = {}

    if not isinstance(payload, list) or len(payload) < 2:
        return out

    data = payload[1]
    if not isinstance(data, list):
        return out

    for item in data:
        if not isinstance(item, dict):
            continue

        iso3 = item.get("countryiso3code")
        if not isinstance(iso3, str) or len(iso3) != 3:
            country = item.get("country") or {}
            if isinstance(country, dict):
                iso3 = country.get("id")

        if not isinstance(iso3, str) or len(iso3) != 3:
            continue

        iso3 = iso3.upper()

        v = item.get("value")
        if v is None:
            continue
        try:
            fv = float(v)
        except (TypeError, ValueError):
            continue

        y_raw = item.get("date")
        try:
            y = int(y_raw)
        except (TypeError, ValueError):
            continue

        if iso3 not in best_year or y > best_year[iso3]:
            best_year[iso3] = y
            out[iso3] = fv

    return out


def _latest_value_and_year_by_iso3(payload: Any) -> Dict[str, Tuple[float, int]]:
    """
    Return latest non-null value and its year per ISO3.
    """
    out: Dict[str, Tuple[float, int]] = {}
    best_year: Dict[str, int] = {}

    if not isinstance(payload, list) or len(payload) < 2:
        return out

    data = payload[1]
    if not isinstance(data, list):
        return out

    for item in data:
        if not isinstance(item, dict):
            continue

        iso3 = item.get("countryiso3code")
        if not isinstance(iso3, str) or len(iso3) != 3:
            country = item.get("country") or {}
            if isinstance(country, dict):
                iso3 = country.get("id")

        if not isinstance(iso3, str) or len(iso3) != 3:
            continue

        iso3 = iso3.upper()

        v = item.get("value")
        if v is None:
            continue
        try:
            fv = float(v)
        except (TypeError, ValueError):
            continue

        y_raw = item.get("date")
        try:
            y = int(y_raw)
        except (TypeError, ValueError):
            continue

        if iso3 not in best_year or y > best_year[iso3]:
            best_year[iso3] = y
            out[iso3] = (fv, y)

    return out


def _extract_indicator_pages(payload: Any) -> int:
    if not isinstance(payload, list) or len(payload) < 1:
        return 1
    meta = payload[0]
    if not isinstance(meta, dict):
        return 1
    try:
        return int(meta.get("pages") or 1)
    except (TypeError, ValueError):
        return 1


def _safe_minmax(xs: List[float]) -> tuple[float, float]:
    if not xs:
        return (0.0, 1.0)
    mn = min(xs)
    mx = max(xs)
    if mn == mx:
        return (mn, mx + 1.0)
    return (mn, mx)


def _normalize_0_100(x: float, mn: float, mx: float) -> float:
    return max(0.0, min(100.0, (x - mn) / (mx - mn) * 100.0))


def _chunk(items: List[str], size: int) -> List[List[str]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def load_base(as_of: str, raw_dir: Path) -> List[Dict[str, Any]]:
    """
    World Bank loader (base dataset).
    - Fetch all countries (paged)
    - Fetch indicators for all countries (chunked + paged)
    - Produce stable output: [{iso3,name,risk_score,confidence}]
    """
    raw_dir.mkdir(parents=True, exist_ok=True)

    year_to = _as_of_year(as_of)
    years = get_int("worldbank", "indicator_years", 5)
    year_from = max(1960, year_to - years)

    countries_all = _list_all_countries(raw_dir=raw_dir, as_of=as_of)
    iso3_all = [c.iso3 for c in countries_all]

    chunk_size = get_int("worldbank", "indicator_chunk_size", 80)

    gdp_latest: Dict[str, Optional[float]] = {}
    pop_latest: Dict[str, Optional[float]] = {}
    gdp_year: Dict[str, Optional[int]] = {}
    pop_year: Dict[str, Optional[int]] = {}

    for group in _chunk(iso3_all, chunk_size):
        p = 1
        pages = 1
        while p <= pages:
            url = _indicator_url(
                group,
                INDICATORS["gdp_current_usd"],
                year_from,
                year_to,
                page=p,
            )
            payload = _http_get_json(url)
            (raw_dir / f"worldbank_gdp_{as_of}_chunk{group[0]}_{p}.json").write_text(
                json.dumps(payload, indent=2),
                encoding="utf-8",
            )
            pages = _extract_indicator_pages(payload)
            gdp_pairs = _latest_value_and_year_by_iso3(payload)
            for iso3, (val, yr) in gdp_pairs.items():
                gdp_latest[iso3] = val
                gdp_year[iso3] = yr
            p += 1

        p = 1
        pages = 1
        while p <= pages:
            url = _indicator_url(
                group,
                INDICATORS["population"],
                year_from,
                year_to,
                page=p,
            )
            payload = _http_get_json(url)
            (raw_dir / f"worldbank_pop_{as_of}_chunk{group[0]}_{p}.json").write_text(
                json.dumps(payload, indent=2),
                encoding="utf-8",
            )
            pages = _extract_indicator_pages(payload)
            pop_pairs = _latest_value_and_year_by_iso3(payload)
            for iso3, (val, yr) in pop_pairs.items():
                pop_latest[iso3] = val
                pop_year[iso3] = yr
            p += 1

    gdp_pc_by_iso3: Dict[str, Optional[float]] = {}
    for iso3 in iso3_all:
        g = gdp_latest.get(iso3)
        p_ = pop_latest.get(iso3)
        if g is None or p_ is None or p_ <= 0:
            gdp_pc_by_iso3[iso3] = None
        else:
            gdp_pc_by_iso3[iso3] = float(g) / float(p_)

    values = [v for v in gdp_pc_by_iso3.values() if isinstance(v, float)]
    mn, mx = _safe_minmax(values)

    name_by_iso3 = {c.iso3: c.name for c in countries_all}

    out: List[Dict[str, Any]] = []
    for iso3 in iso3_all:
        name = name_by_iso3.get(iso3, iso3)

        gdp_pc = gdp_pc_by_iso3.get(iso3)
        if gdp_pc is None:
            risk = 50.0
            conf = 0.2
        else:
            # Richer => lower risk (placeholder)
            score = _normalize_0_100(gdp_pc, mn, mx)
            risk = 100.0 - score
            conf = 0.7

        out.append(
            {
                "iso3": iso3,
                "name": name,
                "risk_score": float(round(risk, 1)),
                "confidence": float(conf),
                "gdp_current_usd": gdp_latest.get(iso3),
                "population": pop_latest.get(iso3),
                "gdp_per_capita": gdp_pc,
                "gdp_year": gdp_year.get(iso3),
                "population_year": pop_year.get(iso3),
            }
        )

    return out
