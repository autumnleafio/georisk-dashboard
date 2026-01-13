from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

_CFG: Dict[str, Any] = {}


def load_config(path: Path) -> Dict[str, Any]:
    """
    Load a JSON config file once at startup.

    The loaded config is stored in a module-level dict so loaders can access it
    without relying on environment variables.
    """
    global _CFG
    _CFG = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(_CFG, dict):
        raise ValueError("Config root must be a JSON object")
    return _CFG


def cfg() -> Dict[str, Any]:
    """Return the current config dict (may be empty if load_config() was not called)."""
    return _CFG


def get_section(section: str) -> Dict[str, Any]:
    """
    Get a top-level section.

    Compatibility behavior:
    - If section == "gdelt" and it doesn't exist, fall back to
      cfg()["sources"]["event"]. This matches your config.georisk.json structure:
      sources.event.kind/window_days/...
    - If section == "ucdp" and it doesn't exist, fall back to
      cfg()["sources"]["event"] for shared options like window_days/...
    - If section == "worldbank" and it doesn't exist, fall back to
      cfg()["worldbank"] (normal).
    """
    root = cfg()

    if section in root and isinstance(root.get(section), dict):
        return root[section]

    if section == "gdelt":
        sources = root.get("sources")
        if isinstance(sources, dict):
            ev = sources.get("event")
            if isinstance(ev, dict):
                return ev

    if section == "ucdp":
        sources = root.get("sources")
        if isinstance(sources, dict):
            ev = sources.get("event")
            if isinstance(ev, dict):
                return ev

    if section == "worldbank":
        wb = root.get("worldbank")
        if isinstance(wb, dict):
            return wb

    if section == "mitre_attack":
        sources = root.get("sources")
        if isinstance(sources, dict):
            cyber = sources.get("cyber")
            if isinstance(cyber, dict):
                return cyber

    return {}


def _get_value(section: str, key: str) -> Any:
    sec = get_section(section)
    return sec.get(key)


def get_str(section: str, key: str, default: str = "") -> str:
    v = _get_value(section, key)
    if v is None:
        return default
    return str(v)


def get_int(section: str, key: str, default: int = 0) -> int:
    v = _get_value(section, key)
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def get_float(section: str, key: str, default: float = 0.0) -> float:
    v = _get_value(section, key)
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def get_bool(section: str, key: str, default: bool = False) -> bool:
    v = _get_value(section, key)
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "yes", "on")
    return default


def get_list(section: str, key: str) -> List[Any]:
    v = _get_value(section, key)
    if isinstance(v, list):
        return v
    return []
