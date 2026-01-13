from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import tempfile
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict

from src.curated.build import build_payloads
from src.curated.config import get_bool, load_config

_ASOF_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass(frozen=True)
class OutputPaths:
    curated_dir: Path
    latest_link: Path
    snapshots_dir: Path


def utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def get_repo_root() -> Path:
    """
    Resolve repository root.

    This file lives at: <repo>/pipeline/src/run.py
    parents[0] = src
    parents[1] = pipeline
    parents[2] = repo root
    """
    return Path(__file__).resolve().parents[2]


def get_data_dir() -> Path:
    """
    Base data directory.
    - Default: <repo>/data (recommended)
    - Override: DATA_DIR env var
    """
    env = os.getenv("DATA_DIR")
    if env:
        return Path(env).expanduser().resolve()
    return (get_repo_root() / "data").resolve()


def build_outputs(data_dir: Path) -> OutputPaths:
    curated_dir = data_dir / "curated"
    latest_link = curated_dir / "latest"
    snapshots_dir = curated_dir / "snapshots"
    return OutputPaths(
        curated_dir=curated_dir,
        latest_link=latest_link,
        snapshots_dir=snapshots_dir,
    )


def normalize_as_of(as_of: str | None) -> str:
    """
    Normalize the snapshot date.
    - If not provided, use today's date in local time.
    - Validate as YYYY-MM-DD.
    """
    if as_of is None:
        return date.today().isoformat()
    if not _ASOF_RE.match(as_of):
        raise ValueError(f"Invalid --as-of: {as_of} (expected YYYY-MM-DD)")
    return as_of


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def atomic_symlink_update(link_path: Path, target_path: Path) -> None:
    """
    Atomically replace a symlink at link_path so it points to target_path.

    If link_path already exists as a *directory* (legacy layout), move it aside first.
    Then create a temporary symlink and os.replace() it into place.
    """
    link_path.parent.mkdir(parents=True, exist_ok=True)

    # If "latest" exists as a directory (not a symlink), move it aside.
    # Some host-mounted volumes may throw OSError on stat; ignore and proceed.
    try:
        if link_path.is_symlink():
            pass
        elif link_path.exists() and link_path.is_dir():
            backup_dir = link_path.parent / (
                f"latest_legacy_backup_{int(datetime.now(timezone.utc).timestamp())}"
            )
            shutil.move(str(link_path), str(backup_dir))
    except OSError:
        try:
            link_path.unlink()
        except OSError:
            pass

    tmp_link = link_path.with_name(f".tmp_latest_{os.getpid()}")
    try:
        if tmp_link.exists() or tmp_link.is_symlink():
            tmp_link.unlink()

        # Use a relative symlink to keep the curated directory portable.
        rel_target = os.path.relpath(str(target_path), start=str(link_path.parent))
        os.symlink(rel_target, str(tmp_link))

        # os.replace is atomic on the same filesystem.
        os.replace(str(tmp_link), str(link_path))
    finally:
        if tmp_link.exists() or tmp_link.is_symlink():
            tmp_link.unlink(missing_ok=True)


def atomic_publish_snapshot_and_latest(
    tmp_dir: Path,
    snapshots_dir: Path,
    latest_link: Path,
    as_of: str,
) -> Path:
    """
    Publish:
      1) tmp_dir -> curated/snapshots/<as_of> (atomic rename)
      2) curated/latest symlink -> curated/snapshots/<as_of> (atomic replace)
    """
    snapshots_dir.mkdir(parents=True, exist_ok=True)
    snapshot_dir = snapshots_dir / as_of

    if snapshot_dir.exists():
        raise FileExistsError(f"Snapshot already exists: {snapshot_dir}")

    # Publish the snapshot by renaming tmp dir into the snapshots directory.
    os.replace(str(tmp_dir), str(snapshot_dir))

    # Update latest symlink to point to the new snapshot.
    atomic_symlink_update(latest_link, snapshot_dir)

    return snapshot_dir


def run_local_etl(data_dir: Path, as_of: str) -> OutputPaths:
    outputs = build_outputs(data_dir)

    # Build curated payloads
    payloads: Dict[str, Any] = build_payloads(data_dir=data_dir, as_of=as_of)

    # Ensure curated dir exists for mkdtemp dir
    outputs.curated_dir.mkdir(parents=True, exist_ok=True)

    # Write into a temp directory first, then publish into snapshots/<as_of>
    tmp_root = Path(
        tempfile.mkdtemp(prefix="curated_tmp_", dir=str(outputs.curated_dir))
    )

    # meta.json
    write_json(tmp_root / "meta.json", payloads["meta"])

    # news.json (optional)
    if "news" in payloads:
        write_json(tmp_root / "news.json", payloads["news"])

    # Country details as split files (write first)
    countries_dir = tmp_root / "countries"
    countries_dir.mkdir(parents=True, exist_ok=True)
    for iso3, detail in payloads["country_details"].items():
        write_json(countries_dir / f"{iso3}.json", detail)

    # Keep only countries that have a detail JSON file under countries/<ISO3>.json
    available_iso3 = {p.stem for p in countries_dir.glob("*.json")}
    payloads["countries"] = [
        c for c in payloads["countries"] if c.get("iso3") in available_iso3
    ]

    # countries.json
    write_json(tmp_root / "countries.json", payloads["countries"])

    # Publish snapshot + update latest symlink
    atomic_publish_snapshot_and_latest(
        tmp_dir=tmp_root,
        snapshots_dir=outputs.snapshots_dir,
        latest_link=outputs.latest_link,
        as_of=as_of,
    )

    return outputs


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--target", choices=["local"], default="local")
    p.add_argument(
        "--as-of",
        dest="as_of",
        default=None,
        help="Snapshot date (YYYY-MM-DD). Defaults to today.",
    )
    p.add_argument(
        "--config",
        default="pipeline/config.georisk.json",
        help="Path to config JSON (default: pipeline/config.georisk.json).",
    )
    return p.parse_args()


def main() -> int:
    args = parse_args()

    # Load config JSON once at startup.
    # This makes source selection deterministic without relying on env vars.
    cfg_path = Path(args.config).expanduser()
    if not cfg_path.is_absolute():
        cfg_path = (get_repo_root() / cfg_path).resolve()
    load_config(cfg_path)

    data_dir = get_data_dir()
    as_of_arg = args.as_of
    if as_of_arg is None and get_bool("ucdp", "auto_as_of_latest", False):
        from src.curated.loaders.ucdp import resolve_latest_date_end

        as_of_arg = resolve_latest_date_end()

    as_of = normalize_as_of(as_of_arg)

    if args.target == "local":
        outputs = run_local_etl(data_dir, as_of=as_of)
        print(f"[OK] Wrote curated snapshot: {outputs.snapshots_dir / as_of}")
        print(f"[OK] Updated latest link: {outputs.latest_link}")
        return 0

    raise ValueError(f"Unknown target: {args.target}")


if __name__ == "__main__":
    raise SystemExit(main())
