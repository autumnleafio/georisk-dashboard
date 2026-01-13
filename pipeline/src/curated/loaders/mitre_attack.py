from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Dict, Iterable, Optional, Set, Tuple
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from src.curated.config import get_int, get_section, get_str
from src.curated.loaders.worldbank import _list_all_countries  # type: ignore

MITRE_ATTACK_URL = (
    "https://raw.githubusercontent.com/mitre/cti/master/"
    "enterprise-attack/enterprise-attack.json"
)
USER_AGENT = "georisk-dashboard-dev/0.1"

# Normalized name aliases (MITRE -> World Bank).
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
    # Common abbreviations after normalization (e.g., "U.S." -> "u s").
    "u s": "united states",
    "u s a": "united states",
    "usa": "united states",
    "u k": "united kingdom",
    "uk": "united kingdom",
    "uae": "united arab emirates",
}

DEFAULT_KEYWORDS: Dict[str, str] = {
    "russian": "russian federation",
    "chinese": "china",
    "iranian": "iran",
    "north korean": "korea, dem. people's rep.",
    "south korean": "korea, rep.",
    "israeli": "israel",
    "palestinian": "west bank and gaza",
    "ukrainian": "ukraine",
    "belarusian": "belarus",
    "syrian": "syrian arab republic",
    "turkish": "turkiye",
    "american": "united states",
    "british": "united kingdom",
}


def _normalize_name(name: str) -> str:
    name = name.lower()
    name = re.sub(r"\(.*?\)", "", name)
    name = re.sub(r"[^a-z0-9]+", " ", name)
    return re.sub(r"\s+", " ", name).strip()


def _http_get_json(url: str, retries: int = 3) -> Any:
    backoff = 1.0
    last_err: Exception | None = None

    for _ in range(retries):
        try:
            req = Request(
                url,
                headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"},
            )
            with urlopen(req, timeout=60) as r:
                raw = r.read()
            return json.loads(raw.decode("utf-8"))
        except (HTTPError, URLError, json.JSONDecodeError) as e:
            last_err = e
            time.sleep(backoff)
            backoff = min(backoff * 2.0, 8.0)

    raise RuntimeError(f"MITRE ATT&CK request failed: {last_err}")


def _load_aliases() -> Dict[str, str]:
    aliases = dict(DEFAULT_NAME_ALIASES)
    sec = get_section("mitre_attack")
    raw = sec.get("country_aliases") if isinstance(sec, dict) else None
    if isinstance(raw, dict):
        for k, v in raw.items():
            k_norm = _normalize_name(str(k))
            v_str = str(v).strip()
            if not k_norm or not v_str:
                continue
            aliases[k_norm] = v_str
    return aliases


def _load_keywords() -> Dict[str, str]:
    keywords = dict(DEFAULT_KEYWORDS)
    sec = get_section("mitre_attack")
    raw = sec.get("country_keywords") if isinstance(sec, dict) else None
    if isinstance(raw, dict):
        for k, v in raw.items():
            k_norm = _normalize_name(str(k))
            v_str = str(v).strip()
            if not k_norm or not v_str:
                continue
            keywords[k_norm] = v_str
    return keywords


def _build_country_terms(
    raw_dir: Path, as_of: str, aliases: Dict[str, str]
) -> Dict[str, str]:
    countries_all = _list_all_countries(raw_dir=raw_dir, as_of=as_of)
    name_to_iso3 = {_normalize_name(c.name): c.iso3 for c in countries_all}

    terms: Dict[str, str] = dict(name_to_iso3)

    for alias_key, target in aliases.items():
        if len(target) == 3 and target.isalpha():
            terms[alias_key] = target.upper()
            continue
        target_norm = _normalize_name(target)
        iso3 = name_to_iso3.get(target_norm)
        if iso3:
            terms[alias_key] = iso3

    keywords = _load_keywords()
    for key, target in keywords.items():
        if len(target) == 3 and target.isalpha():
            terms[key] = target.upper()
            continue
        target_norm = _normalize_name(target)
        iso3 = name_to_iso3.get(target_norm)
        if iso3:
            terms[key] = iso3

    return terms


def _iter_intrusion_sets(payload: Any) -> Iterable[Dict[str, Any]]:
    if not isinstance(payload, dict):
        return []
    objs = payload.get("objects")
    if not isinstance(objs, list):
        return []
    return [o for o in objs if isinstance(o, dict) and o.get("type") == "intrusion-set"]


def _find_countries(desc: str, terms: Dict[str, str]) -> Set[str]:
    if not desc:
        return set()
    desc_norm = f" {_normalize_name(desc)} "
    hits: Set[str] = set()
    for term, iso3 in terms.items():
        if term and f" {term} " in desc_norm:
            hits.add(iso3)
    return hits


def _gather_text_fields(obj: Dict[str, Any]) -> str:
    parts: list[str] = []
    for key in ("name", "description"):
        val = obj.get(key)
        if isinstance(val, str) and val.strip():
            parts.append(val)

    for key in ("aliases", "x_mitre_aliases"):
        val = obj.get(key)
        if isinstance(val, list):
            for item in val:
                if isinstance(item, str) and item.strip():
                    parts.append(item)

    refs = obj.get("external_references")
    if isinstance(refs, list):
        for ref in refs:
            if not isinstance(ref, dict):
                continue
            for key in ("description", "source_name"):
                val = ref.get(key)
                if isinstance(val, str) and val.strip():
                    parts.append(val)

    return " ".join(parts)


def load_cyber(as_of: str, raw_dir: Path) -> Dict[str, Dict[str, Any]]:
    """
    MITRE ATT&CK loader: counts intrusion sets by country mentions.

    Returns:
      { ISO3 -> { score, count, groups } }
    """
    raw_dir.mkdir(parents=True, exist_ok=True)

    source_url = get_str("mitre_attack", "source_url", MITRE_ATTACK_URL).strip()
    group_list_limit = max(0, get_int("mitre_attack", "group_list_limit", 5))
    max_groups = get_int("mitre_attack", "max_groups", 0)

    cache_json = raw_dir / f"mitre_attack_{as_of}.json"
    cache_err = raw_dir / f"mitre_attack_{as_of}.error.txt"

    try:
        payload = _http_get_json(source_url)
        cache_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    except Exception as e:
        cache_err.write_text(
            f"{type(e).__name__}: {e}\nURL: {source_url}\n", encoding="utf-8"
        )
        return {}

    aliases = _load_aliases()
    terms = _build_country_terms(raw_dir=raw_dir, as_of=as_of, aliases=aliases)

    counts_by_iso3: Dict[str, int] = {}
    groups_by_iso3: Dict[str, list[str]] = {}

    group_total = 0
    for obj in _iter_intrusion_sets(payload):
        if obj.get("revoked") or obj.get("x_mitre_deprecated"):
            continue
        name = str(obj.get("name") or "").strip()
        if not name:
            continue

        group_total += 1
        if max_groups > 0 and group_total > max_groups:
            break

        haystack = _gather_text_fields(obj)
        matched = _find_countries(haystack, terms)
        if not matched:
            continue

        for iso3 in matched:
            counts_by_iso3[iso3] = counts_by_iso3.get(iso3, 0) + 1
            if group_list_limit > 0:
                groups = groups_by_iso3.get(iso3)
                if groups is None:
                    groups = []
                    groups_by_iso3[iso3] = groups
                if name not in groups and len(groups) < group_list_limit:
                    groups.append(name)

    values = list(counts_by_iso3.values())
    if values:
        mn = min(values)
        mx = max(values)
    else:
        mn, mx = 0, 1

    out: Dict[str, Dict[str, Any]] = {}
    for iso3, count in counts_by_iso3.items():
        if mx <= mn:
            score = 50.0
        else:
            score = (count - mn) / (mx - mn) * 100.0
        out[iso3] = {
            "score": float(round(score, 1)),
            "count": int(count),
            "groups": groups_by_iso3.get(iso3, []),
        }

    out["_meta"] = {
        "source_url": source_url,
        "group_total": group_total,
        "matched_countries": len(counts_by_iso3),
        "method": "description-country-match",
    }

    return out
