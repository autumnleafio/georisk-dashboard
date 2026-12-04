from __future__ import annotations

import argparse
import fcntl
import logging
import os
import tempfile
import time
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from src.daily_sources import GDELT_EXPORT, ExportPending, collect
from src.gemini import briefing
from src.run import get_data_dir, write_json


def refresh(data_dir: Path, day: date) -> Path:
    directory = data_dir / "daily-risk"
    directory.mkdir(parents=True, exist_ok=True)
    snapshot = directory / f"{day}.json"
    with (directory / ".refresh.lock").open("a") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        if snapshot.exists():
            return snapshot

        countries = collect(day)
        payload = {
            "as_of": day.isoformat(),
            "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "source_url": GDELT_EXPORT.format(day=day.strftime("%Y%m%d")),
            "countries": countries,
            "briefing": briefing(day.isoformat(), countries),
        }
        with tempfile.TemporaryDirectory(prefix=".pending-", dir=directory) as pending:
            staged = Path(pending) / snapshot.name
            write_json(staged, payload)
            os.replace(staged, snapshot)
        logging.info("Published %s with reports for %s countries", day, len(countries))
    return snapshot


def refresh_latest(data_dir: Path, day: date) -> Path:
    try:
        return refresh(data_dir, day)
    except ExportPending:
        logging.info("Waiting for GDELT's %s export", day)
        return refresh(data_dir, day - timedelta(days=1))


def main() -> int:
    parser = argparse.ArgumentParser()
    run_mode = parser.add_mutually_exclusive_group()
    run_mode.add_argument("--watch", action="store_true", help="Check every 30 minutes")
    run_mode.add_argument(
        "--as-of", type=date.fromisoformat, help="Import this UTC day"
    )
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    data_dir = get_data_dir()
    while True:
        yesterday = datetime.now(timezone.utc).date() - timedelta(days=1)
        try:
            if args.as_of:
                refresh(data_dir, args.as_of)
            else:
                refresh_latest(data_dir, yesterday)
        except (
            OSError,
            ValueError,
            ExportPending,
            zipfile.BadZipFile,
            KeyError,
        ) as exc:
            logging.error(
                "Daily refresh failed (%s). Keeping the last snapshot.",
                type(exc).__name__,
            )
            if not args.watch:
                return 1
        if not args.watch:
            return 0
        time.sleep(30 * 60)


if __name__ == "__main__":
    raise SystemExit(main())
