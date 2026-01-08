from __future__ import annotations

import json
from pathlib import Path

from src.run import run_local_etl


def test_run_local_etl_writes_expected_files(tmp_path: Path, monkeypatch) -> None:
    # Use a temp data directory for the test
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    # Run
    outputs = run_local_etl(data_dir, as_of="2000-01-01")

    # Verify files exist
    meta_path = outputs.latest_dir / "meta.json"
    countries_path = outputs.latest_dir / "countries.json"
    jpn_path = outputs.latest_dir / "countries" / "JPN.json"

    assert meta_path.exists()
    assert countries_path.exists()
    assert jpn_path.exists()

    # Verify basic schema
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert "last_updated_utc" in meta
    assert "coverage" in meta

    countries = json.loads(countries_path.read_text(encoding="utf-8"))
    assert isinstance(countries, list)
    assert any(c.get("iso3") == "JPN" for c in countries)

    jpn = json.loads(jpn_path.read_text(encoding="utf-8"))
    assert jpn["iso3"] == "JPN"
    assert "timeseries" in jpn
