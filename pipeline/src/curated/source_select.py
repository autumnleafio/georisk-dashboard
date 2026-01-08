from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

BaseLoader = Callable[..., List[Dict[str, Any]]]
EventLoader = Callable[..., Dict[str, float]]


def select_base_loader() -> BaseLoader:
    """
    Select the base (structural) dataset loader.

    Env:
      BASE_SOURCE=dummy|worldbank|gdelt
    """
    src = (os.getenv("BASE_SOURCE") or "dummy").strip().lower()

    if src == "worldbank":
        from src.curated.loaders.worldbank import load_base  # type: ignore
        return load_base

    if src == "gdelt":
        # Not recommended as "base", but kept for backward compatibility.
        from src.curated.loaders.gdelt import load_base  # type: ignore
        return load_base

    from src.curated.loaders.dummy import load_base  # type: ignore
    return load_base


def select_event_loader() -> Optional[EventLoader]:
    """
    Select the event dataset loader (e.g., news intensity).

    Env:
      EVENT_SOURCE=none|gdelt
    """
    src = (os.getenv("EVENT_SOURCE") or "none").strip().lower()
    if src in {"", "none", "off"}:
        return None

    if src == "gdelt":
        from src.curated.loaders.gdelt import load_event  # type: ignore
        return load_event

    raise ValueError(f"Unknown EVENT_SOURCE: {src}")
