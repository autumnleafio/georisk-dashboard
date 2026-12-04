from __future__ import annotations

import argparse
import fcntl
import json
import logging
import os
import tempfile
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from src.daily_sources import GDELT_EXPORT, ExportPending, collect
from src.gemini import REVIEW_VERSION, briefing
from src.run import get_data_dir, write_json


def review_sources(day: date, countries: list[dict]) -> dict:
    result = briefing(day.isoformat(), countries)
    if result["status"] != "disabled":
        result["review_version"] = REVIEW_VERSION
    return result


def publish_snapshot(snapshot: Path, payload: dict) -> None:
    with tempfile.TemporaryDirectory(
        prefix=".pending-", dir=snapshot.parent
    ) as pending:
        staged = Path(pending) / snapshot.name
        write_json(staged, payload)
        os.replace(staged, snapshot)


def refresh(data_dir: Path, day: date) -> Path:
    directory = data_dir / "daily-risk"
    directory.mkdir(parents=True, exist_ok=True)
    snapshot = directory / f"{day}.json"
    with (directory / ".refresh.lock").open("a") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        if snapshot.exists():
            if os.getenv("GEMINI_API_KEY", "").strip():
                payload = json.loads(snapshot.read_bytes())
                if payload["briefing"].get("review_version", 0) < REVIEW_VERSION:
                    payload["briefing"] = review_sources(day, payload["countries"])
                    publish_snapshot(snapshot, payload)
                    logging.info(
                        "Gemini source selection for %s: %s",
                        day,
                        payload["briefing"]["status"],
                    )
            return snapshot

        countries = collect(day)
        payload = {
            "as_of": day.isoformat(),
            "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "source_url": GDELT_EXPORT.format(day=day.strftime("%Y%m%d")),
            "countries": countries,
            "briefing": review_sources(day, countries),
        }
        publish_snapshot(snapshot, payload)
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
    parser.add_argument("--as-of", type=date.fromisoformat, help="Import this UTC day")
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    data_dir = get_data_dir()
    yesterday = datetime.now(timezone.utc).date() - timedelta(days=1)
    try:
        if args.as_of:
            refresh(data_dir, args.as_of)
        else:
            refresh_latest(data_dir, yesterday)
    except (OSError, ValueError, ExportPending, zipfile.BadZipFile, KeyError) as exc:
        logging.error(
            "Daily refresh failed (%s). Keeping the last snapshot.",
            type(exc).__name__,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
