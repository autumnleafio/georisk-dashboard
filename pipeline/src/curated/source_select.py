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

    if kind == "acled":
        from src.curated.loaders.acled import load_event  # type: ignore

        return load_event

    if kind in ("gdelt+acled", "acled+gdelt"):
        from src.curated.loaders.gdelt import load_event as load_gdelt  # type: ignore
        from src.curated.loaders.acled import load_event as load_acled  # type: ignore

        def load_event(as_of: str, raw_dir):  # type: ignore
            gd = load_gdelt(as_of=as_of, raw_dir=raw_dir)
            ac = load_acled(as_of=as_of, raw_dir=raw_dir)
            out: dict[str, float] = {}
            for iso3 in set(gd) | set(ac):
                vals = []
                if iso3 in gd:
                    vals.append(float(gd[iso3]))
                if iso3 in ac:
                    vals.append(float(ac[iso3]))
                if vals:
                    out[iso3] = sum(vals) / len(vals)
            return out

        return load_event

    return None
