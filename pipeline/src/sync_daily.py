from __future__ import annotations

import json
import logging
import os
import re
import tempfile
from datetime import date
from pathlib import Path

from src.daily_sources import download
from src.run import get_data_dir

REPOSITORY = "autumnleafio/georisk-dashboard"
API = f"https://api.github.com/repos/{REPOSITORY}"
DAILY_PATH = "data/daily-risk"
SNAPSHOT_PATH = re.compile(rf"{DAILY_PATH}/(\d{{4}}-\d{{2}}-\d{{2}})\.json")


def sync_daily(data_dir: Path) -> int:
    ref = json.loads(download(f"{API}/git/ref/heads/main", 32 * 1024))
    commit = ref["object"]["sha"]
    if not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("Expected a GitHub commit SHA")
    manifest = json.loads(
        download(f"{API}/git/trees/{commit}?recursive=1", 16 * 1024 * 1024)
    )
    if manifest["truncated"]:
        raise ValueError("GitHub returned an incomplete file list")

    destination = data_dir / "daily-risk"
    destination.mkdir(parents=True, exist_ok=True)
    imported = 0
    raw = f"https://raw.githubusercontent.com/{REPOSITORY}/{commit}"

    for item in manifest["tree"]:
        match = SNAPSHOT_PATH.fullmatch(item["path"])
        if item["type"] != "blob" or item["mode"] != "100644" or match is None:
            continue
        day = date.fromisoformat(match[1])
        target = destination / f"{day}.json"
        if target.exists():
            continue
        content = download(f"{raw}/{item['path']}", 2 * 1024 * 1024)
        payload = json.loads(content)
        if (
            not isinstance(payload, dict)
            or payload.get("as_of") != day.isoformat()
            or not isinstance(payload.get("updated_at"), str)
            or not isinstance(payload.get("source_url"), str)
            or not isinstance(payload.get("countries"), list)
            or not isinstance(payload.get("briefing"), dict)
        ):
            raise ValueError(f"Invalid daily snapshot for {day}")
        with tempfile.TemporaryDirectory(prefix=".sync-", dir=destination) as pending:
            staged = Path(pending) / target.name
            staged.write_bytes(content)
            try:
                os.link(staged, target)
            except FileExistsError:
                continue
        imported += 1
    return imported


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    try:
        imported = sync_daily(get_data_dir())
        logging.info("Imported %d daily snapshots from GitHub", imported)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        logging.warning(
            "Daily sync could not finish (%s). Using local snapshots.",
            type(exc).__name__,
        )


if __name__ == "__main__":
    main()
