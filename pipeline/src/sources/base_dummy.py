from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List


def load_base(*, as_of: str, raw_dir: Path) -> List[Dict[str, Any]]:
    """
    Dummy base dataset loader.

    This function intentionally matches the unified loader interface:
      load_base(*, as_of: str, raw_dir: Path)

    - as_of   : snapshot date (YYYY-MM-DD)
    - raw_dir : directory for raw cached inputs (unused for now)

    The output schema must stay stable:
      - iso3: str (ISO-3166 alpha-3)
      - name: str
      - risk_score: float (0..100)
      - confidence: float (0..1)
    """
    _ = as_of
    _ = raw_dir

    return [
        {"iso3": "JPN", "name": "Japan", "risk_score": 28.4, "confidence": 0.90},
        {"iso3": "CHN", "name": "China", "risk_score": 47.8, "confidence": 0.84},
        {
            "iso3": "USA",
            "name": "United States",
            "risk_score": 22.1,
            "confidence": 0.92,
        },
    ]
