from __future__ import annotations

import argparse
import json
import os
import shutil
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List


@dataclass(frozen=True)
class OutputPaths:
    latest_dir: Path
    countries_dir: Path


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def get_data_dir() -> Path:
    """
    Base data directory.
    - Default: repository-root/data (recommended)
    - Override: DATA_DIR env var
    """
    env = os.getenv("DATA_DIR")
    if env:
        return Path(env).expanduser().resolve()
    # pipeline/src/run.py -> pipeline -> repo root -> data
    return (Path(__file__).resolve().parents[2] / "data").resolve()


def build_outputs(data_dir: Path) -> OutputPaths:
    latest_dir = data_dir / "curated" / "latest"
    countries_dir = latest_dir / "countries"
    return OutputPaths(latest_dir=latest_dir, countries_dir=countries_dir)


def generate_curated_payloads() -> Dict[str, Any]:
    """
    Minimal curated outputs (dummy data).
    Keep the schema stable; replace values with real ETL later.
    """
    meta = {
        "dataset_version": "dev",
        "last_updated_utc": utc_now_iso(),
        "coverage": {"start": "2025-01", "end": "2025-01"},
        "notes": [
            "This is a development dataset produced by the minimal local ETL.",
            "Replace dummy values with real sources in later iterations.",
        ],
    }

    countries: List[Dict[str, Any]] = [
        {"iso3": "JPN", "name": "Japan", "risk_score": 28.4, "confidence": 0.90},
        {"iso3": "CHN", "name": "China", "risk_score": 47.8, "confidence": 0.84},
        {"iso3": "USA", "name": "United States", "risk_score": 22.1, "confidence": 0.92},
    ]

    jpn = {
        "iso3": "JPN",
        "name": "Japan",
        "latest": {"risk_score": 28.4, "confidence": 0.90},
        "timeseries": [
            {
                "period": "2025-01",
                "risk_score": 28.4,
                "drivers": {
                    "conflict": 20,
                    "political": 25,
                    "economic": 30,
                    "cyber": 40,
                },
            }
        ],
        "notes": "Dummy country detail for early UI/API integration.",
    }

    return {"meta": meta, "countries": countries, "country_details": {"JPN": jpn}}


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def atomic_publish(tmp_latest_dir: Path, latest_dir: Path) -> None:
    """
    Publish tmp_latest_dir -> latest_dir atomically as much as possible.
    Strategy:
      - If latest exists, move it aside as backup
      - Move tmp into place
      - Cleanup backup
    """
    latest_dir.parent.mkdir(parents=True, exist_ok=True)
    backup_dir = latest_dir.parent / f"latest_backup_{int(datetime.now(timezone.utc).timestamp())}"

    if latest_dir.exists():
        shutil.move(str(latest_dir), str(backup_dir))

    shutil.move(str(tmp_latest_dir), str(latest_dir))

    if backup_dir.exists():
        shutil.rmtree(backup_dir, ignore_errors=True)


def run_local_etl(data_dir: Path) -> OutputPaths:
    outputs = build_outputs(data_dir)
    payloads = generate_curated_payloads()

    # Ensure parent exists for mkdtemp dir
    outputs.latest_dir.parent.mkdir(parents=True, exist_ok=True)

    # Write into a temp directory first, then swap into curated/latest
    tmp_root = Path(tempfile.mkdtemp(prefix="curated_tmp_", dir=str(outputs.latest_dir.parent)))
    tmp_latest = tmp_root  # this temp dir becomes the new "latest"

    write_json(tmp_latest / "meta.json", payloads["meta"])

    # Country details as split files (write first)
    countries_dir = tmp_latest / "countries"
    countries_dir.mkdir(parents=True, exist_ok=True)

    for iso3, detail in payloads["country_details"].items():
        write_json(countries_dir / f"{iso3}.json", detail)

    # Now compute available ISO3 from actually-written files
    available_iso3 = {p.stem for p in countries_dir.glob("*.json")}

    # Keep only countries that have a detail JSON file under countries/<ISO3>.json
    payloads["countries"] = [
        c for c in payloads["countries"]
        if c.get("iso3") in available_iso3
    ]

    write_json(tmp_latest / "countries.json", payloads["countries"])

    # Country details as split files
    for iso3, detail in payloads["country_details"].items():
        write_json(tmp_latest / "countries" / f"{iso3}.json", detail)

    atomic_publish(tmp_latest_dir=tmp_latest, latest_dir=outputs.latest_dir)
    return outputs


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--target", choices=["local"], default="local")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    data_dir = get_data_dir()

    if args.target == "local":
        outputs = run_local_etl(data_dir)
        print(f"[OK] Wrote curated data to: {outputs.latest_dir}")
        return 0

    raise ValueError(f"Unknown target: {args.target}")


if __name__ == "__main__":
    raise SystemExit(main())
