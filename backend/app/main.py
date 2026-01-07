from __future__ import annotations

import json
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse


def get_data_dir() -> Path:
    env = os.getenv("DATA_DIR")
    if env:
        return Path(env).expanduser().resolve()
    # backend/app/main.py -> backend -> repo root -> data
    return (Path(__file__).resolve().parents[2] / "data").resolve()


def curated_latest_dir() -> Path:
    return get_data_dir() / "curated" / "latest"


def read_json(path: Path) -> dict | list:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise HTTPException(
            status_code=404,
            detail=f"Not found: {path.relative_to(get_data_dir()) if path.exists() is False else str(path)}",
        )
    except json.JSONDecodeError:
        raise HTTPException(status_code=500, detail=f"Invalid JSON: {path}")


app = FastAPI(title="GeoRisk Local API", version="0.1.0")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/meta")
def meta() -> JSONResponse:
    path = curated_latest_dir() / "meta.json"
    return JSONResponse(read_json(path))


@app.get("/countries")
def countries() -> JSONResponse:
    path = curated_latest_dir() / "countries.json"
    return JSONResponse(read_json(path))


@app.get("/countries/{iso3}")
def country_detail(iso3: str) -> JSONResponse:
    iso3_u = iso3.upper()
    path = curated_latest_dir() / "countries" / f"{iso3_u}.json"
    return JSONResponse(read_json(path))
