from __future__ import annotations

import json
import os
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from statistics import median

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

_ASOF_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def get_data_dir() -> Path:
    env = os.getenv("DATA_DIR")
    if env:
        return Path(env).expanduser().resolve()
    # backend/app/main.py -> backend -> repo root -> data
    return (Path(__file__).resolve().parents[2] / "data").resolve()


def curated_snapshots_dir() -> Path:
    return get_data_dir() / "curated" / "snapshots"


def curated_latest_dir() -> Path:
    # "latest" is a symlink to snapshots/<as_of>
    return get_data_dir() / "curated" / "latest"


def resolve_curated_dir(as_of: str | None) -> Path:
    """
    Resolve the curated directory.
    - If as_of is provided, use curated/snapshots/<as_of>.
    - Otherwise, use curated/latest (symlink).
    """
    if as_of is None:
        latest = curated_latest_dir()
        if latest.is_symlink():
            try:
                resolved = latest.resolve()
                if resolved.exists():
                    return resolved
            except OSError:
                pass
        try:
            if latest.exists():
                return latest
        except OSError:
            pass
        snaps = curated_snapshots_dir()
        if snaps.exists():
            return max((p for p in snaps.iterdir() if p.is_dir()), default=latest)
        return latest

    if not _ASOF_RE.match(as_of):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid as_of: {as_of} (expected YYYY-MM-DD)",
        )

    snap = curated_snapshots_dir() / as_of
    if not snap.exists():
        raise HTTPException(status_code=404, detail=f"Snapshot not found: {as_of}")

    return snap


def read_json_file(path: Path) -> dict | list:
    """
    Read a JSON file.
    Note: We intentionally do NOT leak filesystem paths in error messages.
    """
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Not found")
    except json.JSONDecodeError:
        raise HTTPException(status_code=500, detail="Invalid JSON")


def _safe_float(value: object) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _list_snapshot_dirs() -> list[Path]:
    snaps = curated_snapshots_dir()
    if not snaps.exists():
        return []
    dirs = []
    for p in snaps.iterdir():
        if p.is_dir() and _ASOF_RE.match(p.name):
            dirs.append(p)
    return sorted(dirs)


def _parse_asof(value: str, label: str) -> date:
    if not _ASOF_RE.match(value):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid {label}: {value} (expected YYYY-MM-DD)",
        )
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail=f"Invalid {label}: {value}"
        ) from exc


app = FastAPI(title="GeoRisk Local API", version="0.1.0")

# Enable CORS for the frontend dev server.
# Without this, browser fetch() from http://localhost:3000 will fail.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


def daily_coverage(directory: Path, snapshot: dict, today: date) -> dict:
    as_of = date.fromisoformat(snapshot["as_of"])
    recent_days = [today - timedelta(days=offset) for offset in range(7, 0, -1)]
    missing = [
        day.isoformat()
        for day in recent_days
        if not (directory / f"{day}.json").is_file()
    ]
    history = []
    for offset in range(1, 29):
        day = as_of - timedelta(days=offset)
        try:
            earlier = read_json_file(directory / f"{day}.json")
        except HTTPException:
            continue
        if (
            isinstance(earlier, dict)
            and earlier.get("as_of") == day.isoformat()
            and isinstance(earlier.get("countries"), list)
        ):
            history.append(
                {
                    country["iso3"]: country["report_count"]
                    for country in earlier["countries"]
                }
            )
    medians = {}
    if len(history) >= 14:
        medians = {
            iso3: median(day.get(iso3, 0) for day in history)
            for iso3 in (country["iso3"] for country in snapshot["countries"])
        }
    return {
        "missing_last_7_days": missing,
        "baseline_days": len(history),
        "baseline_median": medians,
    }


@app.get("/daily-risk")
def daily_risk(as_of: str | None = Query(default=None)) -> JSONResponse:
    directory = get_data_dir() / "daily-risk"
    if as_of is not None:
        day = _parse_asof(as_of, "as_of")
        return JSONResponse(read_json_file(directory / f"{day}.json"))

    snapshots = (
        item
        for item in directory.glob("*.json")
        if _ASOF_RE.fullmatch(item.stem) and item.is_file()
    )
    latest = max(snapshots, default=None)
    if latest is None:
        raise HTTPException(status_code=404, detail="Daily risk data is not available")
    snapshot = read_json_file(latest)
    if not isinstance(snapshot, dict):
        raise HTTPException(status_code=500, detail="Invalid daily snapshot")
    return JSONResponse(
        {
            **snapshot,
            "coverage": daily_coverage(
                directory, snapshot, datetime.now(timezone.utc).date()
            ),
        }
    )


@app.get("/meta")
def meta(as_of: str | None = Query(default=None)) -> JSONResponse:
    base = resolve_curated_dir(as_of)
    path = base / "meta.json"
    try:
        return JSONResponse(read_json_file(path))
    except HTTPException as e:
        # Keep meta errors clean and consistent.
        if e.status_code == 404 and e.detail == "Not found":
            raise HTTPException(status_code=404, detail="Meta not found")
        raise


@app.get("/countries")
def countries(as_of: str | None = Query(default=None)) -> JSONResponse:
    base = resolve_curated_dir(as_of)
    path = base / "countries.json"
    try:
        return JSONResponse(read_json_file(path))
    except HTTPException as e:
        if e.status_code == 404 and e.detail == "Not found":
            raise HTTPException(status_code=404, detail="Countries index not found")
        raise


@app.get("/news")
def news(as_of: str | None = Query(default=None)) -> JSONResponse:
    base = resolve_curated_dir(as_of)
    path = base / "news.json"
    try:
        return JSONResponse(read_json_file(path))
    except HTTPException as e:
        if e.status_code == 404:
            return JSONResponse([])
        raise


@app.get("/countries/{iso3}/news")
def country_news(
    iso3: str,
    as_of: str | None = Query(default=None),
    limit: int = Query(default=0, ge=0, le=200),
) -> JSONResponse:
    base = resolve_curated_dir(as_of)
    path = base / "news.json"
    try:
        items = read_json_file(path)
    except HTTPException as e:
        if e.status_code == 404:
            return JSONResponse([])
        raise

    if not isinstance(items, list):
        return JSONResponse([])

    iso3_u = iso3.upper()
    filtered = [
        item
        for item in items
        if isinstance(item, dict) and str(item.get("iso3") or "").upper() == iso3_u
    ]
    if limit > 0:
        filtered = filtered[:limit]
    return JSONResponse(filtered)


@app.get("/countries/{iso3}")
def country_detail(iso3: str, as_of: str | None = Query(default=None)) -> JSONResponse:
    base = resolve_curated_dir(as_of)
    iso3_u = iso3.upper()
    path = base / "countries" / f"{iso3_u}.json"

    try:
        return JSONResponse(read_json_file(path))
    except HTTPException as e:
        if e.status_code == 404:
            # Hide internal paths; give a semantic message instead.
            raise HTTPException(status_code=404, detail=f"Country not found: {iso3_u}")
        raise


@app.get("/countries/{iso3}/timeseries")
def country_timeseries(
    iso3: str,
    limit: int = Query(default=12, ge=1, le=60),
    start: str | None = Query(default=None),
    end: str | None = Query(default=None),
    interval: str | None = Query(default=None),
) -> JSONResponse:
    iso3_u = iso3.upper()
    snapshots = _list_snapshot_dirs()
    if not snapshots:
        return JSONResponse([])

    start_date = _parse_asof(start, "start") if start else None
    end_date = _parse_asof(end, "end") if end else None

    filtered: list[Path] = []
    for snap in snapshots:
        snap_date = _parse_asof(snap.name, "snapshot")
        if start_date and snap_date < start_date:
            continue
        if end_date and snap_date > end_date:
            continue
        filtered.append(snap)

    if interval and interval.lower() == "month":
        by_month: dict[str, Path] = {}
        for snap in filtered:
            month_key = snap.name[:7]
            by_month[month_key] = snap
        filtered = [by_month[k] for k in sorted(by_month.keys())]

    if limit and len(filtered) > limit:
        filtered = filtered[-limit:]

    entries: list[dict] = []
    for snap in filtered:
        path = snap / "countries" / f"{iso3_u}.json"
        if not path.exists():
            continue
        data = read_json_file(path)
        if not isinstance(data, dict):
            continue
        score = data.get("score")
        if not isinstance(score, dict):
            score = {}
        entries.append(
            {
                "as_of": snap.name,
                "total": _safe_float(score.get("total")),
                "base": _safe_float(score.get("base")),
                "event": _safe_float(score.get("event")),
                "confidence": _safe_float(data.get("confidence")),
            }
        )

    entries.sort(key=lambda x: x.get("as_of") or "")
    return JSONResponse(entries)
