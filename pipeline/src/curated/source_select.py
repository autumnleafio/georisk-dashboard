from __future__ import annotations

from typing import Any, Callable, Optional

from src.curated.config import cfg

Loader = Callable[..., Any]


def select_base_loader() -> Loader:
    """
    Select base loader from config.

    Expected config:
      {
        "sources": {
          "base": { "kind": "worldbank" }
        }
      }
    """
    root = cfg()
    kind = "dummy"

    sources = root.get("sources")
    if isinstance(sources, dict):
        base = sources.get("base")
        if isinstance(base, dict):
            kind = str(base.get("kind") or "dummy").strip().lower()

    if kind == "worldbank":
        from src.curated.loaders.worldbank import load_base  # type: ignore

        return load_base

    if kind == "gdelt":
        from src.curated.loaders.gdelt import load_base  # type: ignore

        return load_base

    from src.curated.loaders.dummy import load_base  # type: ignore

    return load_base


def select_event_loader() -> Optional[Loader]:
    """
    Select event loader from config.

    Expected config:
      {
        "sources": {
          "event": { "kind": "gdelt", ... }
        }
      }
    """
    root = cfg()
    kind: Optional[str] = None

    sources = root.get("sources")
    if isinstance(sources, dict):
        ev = sources.get("event")
        if isinstance(ev, dict):
            kind = str(ev.get("kind") or "").strip().lower()

    if not kind:
        return None

    if kind == "gdelt":
        from src.curated.loaders.gdelt import load_event  # type: ignore

        return load_event

    if kind == "ucdp":
        from src.curated.loaders.ucdp import load_event  # type: ignore

        return load_event

    return None


def select_cyber_loader() -> Optional[Loader]:
    """
    Select cyber loader from config.

    Expected config:
      {
        "sources": {
          "cyber": { "kind": "mitre_attack", ... }
        }
      }
    """
    root = cfg()
    kind: Optional[str] = None

    sources = root.get("sources")
    if isinstance(sources, dict):
        cyber = sources.get("cyber")
        if isinstance(cyber, dict):
            kind = str(cyber.get("kind") or "").strip().lower()

    if not kind:
        return None

    if kind == "mitre_attack":
        from src.curated.loaders.mitre_attack import load_cyber  # type: ignore

        return load_cyber

    return None
