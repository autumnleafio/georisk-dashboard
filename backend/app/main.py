from __future__ import annotations

import json
import os
import re
from pathlib import Path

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
            candidates = [p for p in snaps.iterdir() if p.is_dir()]
            if candidates:
                return sorted(candidates)[-1]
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
