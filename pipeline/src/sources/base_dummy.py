from __future__ import annotations

from typing import Any, Dict, List


def load_base(as_of: str) -> List[Dict[str, Any]]:
    """
    Dummy base dataset loader.
    Replace this function with a real loader later (CSV/API/DB).
    The output schema must stay stable:
      - iso3: str (ISO-3166 alpha-3)
      - name: str
      - risk_score: float (0..100)
      - confidence: float (0..1)
    """
    _ = as_of  # Kept for signature stability; not used in the dummy loader.
    return [
        {"iso3": "JPN", "name": "Japan", "risk_score": 28.4, "confidence": 0.90},
        {"iso3": "CHN", "name": "China", "risk_score": 47.8, "confidence": 0.84},
        {"iso3": "USA", "name": "United States", "risk_score": 22.1, "confidence": 0.92},
    ]
