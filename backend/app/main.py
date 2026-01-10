from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import boto3
from botocore.exceptions import ClientError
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


def curated_base_url() -> str | None:
    url = os.getenv("CURATED_BASE_URL")
    if url:
        return url.rstrip("/")
    return None


def r2_config() -> dict[str, str] | None:
    bucket = os.getenv("R2_BUCKET")
    endpoint = os.getenv("R2_ENDPOINT_URL")
    access_key = os.getenv("R2_ACCESS_KEY_ID")
    secret_key = os.getenv("R2_SECRET_ACCESS_KEY")
    if not all([bucket, endpoint, access_key, secret_key]):
        return None
    return {
        "bucket": bucket,
        "endpoint": endpoint,
        "access_key": access_key,
        "secret_key": secret_key,
    }


_s3_client = None


def get_s3_client():
    global _s3_client
    if _s3_client is not None:
        return _s3_client
    cfg = r2_config()
    if not cfg:
        return None
    _s3_client = boto3.client(
        "s3",
        region_name="auto",
        endpoint_url=cfg["endpoint"],
        aws_access_key_id=cfg["access_key"],
        aws_secret_access_key=cfg["secret_key"],
    )
    return _s3_client


@dataclass(frozen=True)
class CuratedLocation:
    mode: str
    base: Path | str


def resolve_curated_base(as_of: str | None) -> CuratedLocation:
    """
    Resolve the curated directory or base location.
    - If as_of is provided, use curated/snapshots/<as_of>.
    - Otherwise, use curated/latest (symlink).
    """
    if r2_config():
        if as_of is None:
            return CuratedLocation(mode="r2", base="latest")
        if not _ASOF_RE.match(as_of):
            raise HTTPException(
                status_code=400,
                detail=f"Invalid as_of: {as_of} (expected YYYY-MM-DD)",
            )
        return CuratedLocation(mode="r2", base=f"snapshots/{as_of}")

    base_url = curated_base_url()
    if base_url:
        if as_of is None:
            return CuratedLocation(mode="http", base=f"{base_url}/latest")
        if not _ASOF_RE.match(as_of):
            raise HTTPException(
                status_code=400,
                detail=f"Invalid as_of: {as_of} (expected YYYY-MM-DD)",
            )
        return CuratedLocation(mode="http", base=f"{base_url}/snapshots/{as_of}")

    if as_of is None:
        latest = curated_latest_dir()
        if latest.is_symlink():
            try:
                resolved = latest.resolve()
                if resolved.exists():
                    return CuratedLocation(mode="local", base=resolved)
            except OSError:
                pass
        try:
            if latest.exists():
                return CuratedLocation(mode="local", base=latest)
        except OSError:
            pass
        snaps = curated_snapshots_dir()
        if snaps.exists():
            candidates = [p for p in snaps.iterdir() if p.is_dir()]
            if candidates:
                return CuratedLocation(mode="local", base=sorted(candidates)[-1])
        return CuratedLocation(mode="local", base=latest)

    if not _ASOF_RE.match(as_of):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid as_of: {as_of} (expected YYYY-MM-DD)",
        )

    snap = curated_snapshots_dir() / as_of
    if not snap.exists():
        raise HTTPException(status_code=404, detail=f"Snapshot not found: {as_of}")

    return CuratedLocation(mode="local", base=snap)


def read_json_file(location: CuratedLocation, *parts: str) -> dict | list:
    """
    Read a JSON file.
    Note: We intentionally do NOT leak filesystem paths in error messages.
    """
    if location.mode == "local":
        assert isinstance(location.base, Path)
        path = location.base.joinpath(*parts)
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise HTTPException(status_code=404, detail="Not found")
        except json.JSONDecodeError:
            raise HTTPException(status_code=500, detail="Invalid JSON")

    if location.mode == "http":
        assert isinstance(location.base, str)
        base_url = location.base.rstrip("/")
        url = f"{base_url}/{'/'.join(parts)}"
        try:
            req = Request(url, headers={"User-Agent": "georisk-dashboard-api/0.1"})
            with urlopen(req, timeout=15) as resp:
                payload = resp.read().decode("utf-8")
            return json.loads(payload)
        except HTTPError as e:
            if e.code == 404:
                raise HTTPException(status_code=404, detail="Not found")
            raise HTTPException(status_code=502, detail="Upstream error")
        except (URLError, TimeoutError):
            raise HTTPException(status_code=502, detail="Upstream error")
        except json.JSONDecodeError:
            raise HTTPException(status_code=502, detail="Invalid JSON")

    if location.mode == "r2":
        assert isinstance(location.base, str)
        cfg = r2_config()
        client = get_s3_client()
        if not cfg or client is None:
            raise HTTPException(status_code=500, detail="R2 is not configured")
        key = f"{location.base}/{'/'.join(parts)}"
        try:
            obj = client.get_object(Bucket=cfg["bucket"], Key=key)
            payload = obj["Body"].read().decode("utf-8")
            return json.loads(payload)
        except ClientError as e:
            code = e.response.get("Error", {}).get("Code")
            if code in ("NoSuchKey", "404", "NotFound"):
                raise HTTPException(status_code=404, detail="Not found")
            raise HTTPException(status_code=502, detail="Upstream error")
        except json.JSONDecodeError:
            raise HTTPException(status_code=502, detail="Invalid JSON")

    raise HTTPException(status_code=500, detail="Unknown curated source")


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
    location = resolve_curated_base(as_of)
    try:
        return JSONResponse(read_json_file(location, "meta.json"))
    except HTTPException as e:
        # Keep meta errors clean and consistent.
        if e.status_code == 404 and e.detail == "Not found":
            raise HTTPException(status_code=404, detail="Meta not found")
        raise


@app.get("/countries")
def countries(as_of: str | None = Query(default=None)) -> JSONResponse:
    location = resolve_curated_base(as_of)
    try:
        return JSONResponse(read_json_file(location, "countries.json"))
    except HTTPException as e:
        if e.status_code == 404 and e.detail == "Not found":
            raise HTTPException(status_code=404, detail="Countries index not found")
        raise


@app.get("/countries/{iso3}")
def country_detail(iso3: str, as_of: str | None = Query(default=None)) -> JSONResponse:
    location = resolve_curated_base(as_of)
    iso3_u = iso3.upper()

    try:
        return JSONResponse(read_json_file(location, "countries", f"{iso3_u}.json"))
    except HTTPException as e:
        if e.status_code == 404:
            # Hide internal paths; give a semantic message instead.
            raise HTTPException(status_code=404, detail=f"Country not found: {iso3_u}")
        raise
