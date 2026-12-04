from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src import sync_daily


def test_sync_imports_new_snapshots_and_keeps_local_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = tmp_path / "daily-risk"
    directory.mkdir()
    existing = directory / "2026-12-01.json"
    existing.write_text("local snapshot")
    paths = [
        "data/daily-risk/2026-12-01.json",
        "data/daily-risk/2026-12-02.json",
        "data/daily-risk/.refresh.lock",
        "data/curated/snapshots/2026-12-02.json",
    ]
    payload = {
        "as_of": "2026-12-02",
        "updated_at": "2026-12-03T14:23:00+00:00",
        "source_url": "https://data.gdeltproject.org/events/20261202.export.CSV.zip",
        "countries": [],
        "briefing": {"status": "disabled"},
    }
    downloads = []

    def fake_download(url: str, limit: int) -> bytes:
        downloads.append(url)
        if "/git/ref/" in url:
            return json.dumps({"object": {"sha": "a" * 40}}).encode()
        if "/git/trees/" in url:
            content = json.dumps(payload).encode()
            return json.dumps(
                {
                    "truncated": False,
                    "tree": [
                        {
                            "path": path,
                            "type": "blob",
                            "mode": "100644",
                            "sha": hashlib.sha1(
                                f"blob {len(content)}\0".encode() + content,
                                usedforsecurity=False,
                            ).hexdigest(),
                        }
                        for path in paths
                    ],
                }
            ).encode()
        assert url.endswith("/2026-12-02.json")
        assert "a" * 40 in url
        return json.dumps(payload).encode()

    monkeypatch.setattr(sync_daily, "download", fake_download)
    assert sync_daily.sync_daily(tmp_path) == 1
    assert existing.read_text() == "local snapshot"
    assert json.loads((directory / "2026-12-02.json").read_bytes()) == payload
    assert sync_daily.sync_daily(tmp_path) == 0
    assert sum(url.startswith("https://raw.") for url in downloads) == 1

    payload["briefing"] = {
        "status": "ready",
        "review_version": 2,
        "evidence_ids": ["event-42"],
    }
    assert sync_daily.sync_daily(tmp_path) == 1
    assert json.loads((directory / "2026-12-02.json").read_bytes()) == payload
    assert sync_daily.sync_daily(tmp_path) == 0
