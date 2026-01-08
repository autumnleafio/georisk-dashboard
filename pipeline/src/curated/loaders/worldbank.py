from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlencode
from urllib.request import Request, urlopen


# World Bank indicator codes (v2).
# You can swap these later without changing the loader interface.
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
    World Bank /country API includes "Aggregates" (regions / income groups / world totals).
    We want only sovereign countries, so exclude those rows.
    """
    region = item.get("region") or {}
    region_value = (region.get("value") or "").strip()

    # Aggregates (World, High income, East Asia & Pacific, etc.)
    if region_value == "Aggregates":
        return True

    # Invalid/missing codes
    iso3 = (item.get("id") or "").strip()
    iso2 = (item.get("iso2Code") or "").strip()
    if not iso3 or not iso2:
        return True

    # World Bank typically uses ISO3 in "id". Keep it strict.
    if len(iso3) != 3:
        return True

    return False


def _list_all_countries(raw_dir: Path, as_of: str) -> List[CountryInfo]:
    """
    Fetch ALL countries from World Bank Country API with pagination.
    We exclude aggregates and invalid rows.
    """
    raw_dir.mkdir(parents=True, exist_ok=True)

    out: List[CountryInfo] = []

    # World Bank: /country?format=json&page=N&per_page=...
    page = 1
    pages = 1
    per_page = 300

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

        # Cache raw payload for reproducibility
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

                # Exclude aggregates and invalid rows
                if _wb_is_aggregate_or_invalid_country(item):
                    continue

                iso2 = item.get("iso2Code")
                iso3 = item.get("id")
                name = item.get("name")

                if not isinstance(iso2, str) or len(iso2) != 2:
                    continue
                if not isinstance(iso3, str) or len(iso3) != 3:
                    continue
                if not isinstance(name, str) or not name.strip():
                    continue

                iso3_u = iso3.strip().upper()

                # Extra safety: exclude known non-country codes if any slip in
                if iso3_u in {"WLD"}:
                    continue

                out.append(
                    CountryInfo(
                        iso2=iso2.strip().upper(),
                        iso3=iso3_u,
                        name=name.strip(),
                    )
                )

        page += 1

    # Deduplicate by ISO3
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
    # /country/JPN;USA/indicator/SP.POP.TOTL?format=json&date=2020:2024&per_page=...&page=...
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
    Choose latest non-null value per country.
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

        country = item.get("country") or {}
        iso3 = None
        if isinstance(country, dict):
            iso3 = country.get("id")
        if not isinstance(iso3, str) or len(iso3) != 3:
            continue
        iso3_u = iso3.upper()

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

        if iso3_u not in best_year or y > best_year[iso3_u]:
            best_year[iso3_u] = y
            out[iso3_u] = fv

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
    year_from = max(1960, year_to - 5)

    # 1) Get all countries (paged)
    countries_all = _list_all_countries(raw_dir=raw_dir, as_of=as_of)

    # Keep only ISO3 list
    iso3_all = [c.iso3 for c in countries_all]

    # 2) Fetch indicators (chunked to avoid huge URL)
    # World Bank supports multiple countries using ; separator.
    # We'll chunk to keep URL length reasonable.
    chunk_size = 80

    gdp_latest: Dict[str, Optional[float]] = {}
    pop_latest: Dict[str, Optional[float]] = {}

    for group in _chunk(iso3_all, chunk_size):
        # GDP pages
        p = 1
        pages = 1
        while p <= pages:
            url = _indicator_url(group, INDICATORS["gdp_current_usd"], year_from, year_to, page=p)
            payload = _http_get_json(url)
            (raw_dir / f"worldbank_gdp_{as_of}_chunk{group[0]}_{p}.json").write_text(
                json.dumps(payload, indent=2),
                encoding="utf-8",
            )
            pages = _extract_indicator_pages(payload)
            vals = _latest_value_by_iso3(payload)
            gdp_latest.update(vals)
            p += 1

        # Population pages
        p = 1
        pages = 1
        while p <= pages:
            url = _indicator_url(group, INDICATORS["population"], year_from, year_to, page=p)
            payload = _http_get_json(url)
            (raw_dir / f"worldbank_pop_{as_of}_chunk{group[0]}_{p}.json").write_text(
                json.dumps(payload, indent=2),
                encoding="utf-8",
            )
            pages = _extract_indicator_pages(payload)
            vals = _latest_value_by_iso3(payload)
            pop_latest.update(vals)
            p += 1

    # 3) Simple placeholder scoring (GDP per capita inverted)
    gdp_pc_by_iso3: Dict[str, Optional[float]] = {}
    for iso3 in iso3_all:
        g = gdp_latest.get(iso3)
        p = pop_latest.get(iso3)
        if g is None or p is None or p <= 0:
            gdp_pc_by_iso3[iso3] = None
        else:
            gdp_pc_by_iso3[iso3] = float(g) / float(p)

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
            # richer => lower risk (placeholder)
            score = _normalize_0_100(gdp_pc, mn, mx)
            risk = 100.0 - score
            conf = 0.7

        out.append(
            {
                "iso3": iso3,
                "name": name,
                "risk_score": float(round(risk, 1)),
                "confidence": float(conf),
            }
        )

    return out
