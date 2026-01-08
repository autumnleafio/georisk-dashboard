from __future__ import annotations

from pathlib import Path

from src.run import run_local_etl


def test_run_local_etl_writes_expected_files(tmp_path: Path) -> None:
    # Use a temp data directory for the test
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    as_of = "2000-01-01"

    # Run
    outputs = run_local_etl(data_dir, as_of=as_of)

    # Paths
    snapshot_dir = outputs.snapshots_dir / as_of
    latest_link = outputs.latest_link  # curated/latest (symlink)

    # Verify snapshot directory exists
    assert snapshot_dir.exists()
    assert snapshot_dir.is_dir()

    # Verify latest is a symlink to the snapshot
    assert latest_link.exists()
    assert latest_link.is_symlink()

    # Resolve where latest points
    latest_target = latest_link.resolve()
    assert latest_target == snapshot_dir.resolve()

    # Verify expected files exist under snapshot
    assert (snapshot_dir / "meta.json").exists()
    assert (snapshot_dir / "countries.json").exists()
    assert (snapshot_dir / "countries").exists()
    assert (snapshot_dir / "countries" / "JPN.json").exists()
