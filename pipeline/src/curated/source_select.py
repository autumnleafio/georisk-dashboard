from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, List, Callable


Loader = Callable[[str, Path], List[Dict[str, object]]]


def select_base_loader() -> Loader:
    """
    Select the base data loader.

    Use:
      - CURATED_SOURCE=external  -> external API loader (src.sources.base_http)
      - CURATED_SOURCE=dummy     -> dummy loader (src.sources.base_dummy)
    """
    src = os.environ.get("CURATED_SOURCE", "dummy").strip().lower()

    if src == "external":
        from src.sources.base_http import load_base as load_base_external
        return load_base_external

    from src.sources.base_dummy import load_base as load_base_dummy
    return load_base_dummy
