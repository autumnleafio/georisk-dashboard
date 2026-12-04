from __future__ import annotations

import io
import json
import zipfile
from datetime import date
from pathlib import Path

import pytest

from src import daily, gemini
from src.daily_sources import ExportPending, country_reports

DAY = date(2026, 12, 2)


def export(*records: tuple[str, str, str, str], root: str = "1") -> bytes:
    buffer = io.BytesIO()
    lines = []
    for number, (added, category, country, url) in enumerate(records):
        fields = [""] * 58
        fields[0], fields[1], fields[25] = str(number), "20261130", root
        fields[28], fields[51], fields[56], fields[57] = category, country, added, url
        lines.append("\t".join(fields))
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("20261202.export.CSV", "\n".join(lines))
    return buffer.getvalue()


def test_gdelt_report_counts_use_action_geography_and_export_date() -> None:
    archive = export(
        ("20261202", "14", "JA", "https://example.com/one#anchor"),
        ("20261202", "19", "JA", "https://example.com/one"),
        ("20261202", "17", "JA", "https://example.com/two"),
        ("20261202", "08", "JA", "https://example.com/cooperation"),
        ("20261202", "19", "JA", "javascript:placeholder"),
        ("20261202", "19", "JA", "https://thehardtackle.com/analysis/example"),
        ("20261202", "19", "JA", "https://example.com/sport/example"),
        ("20261202", "19", "XX", "https://example.com/unmapped"),
        ("20261201", "14", "JA", "https://example.com/old-export"),
    )
    result = country_reports(archive, DAY, {"JA": ("JPN", "Japan")})
    assert len(result) == 1
    assert result[0]["iso3"] == "JPN"
    assert result[0]["report_count"] == 2
    first = result[0]["evidence"][0]
    assert first == {
        "id": "GDELT-1",
        "category": "Fighting",
        "event_date": "2026-11-30",
        "url": "https://example.com/one",
    }


def test_gdelt_skips_events_outside_the_lead() -> None:
    archive = export(("20261202", "19", "JA", "https://example.com/article"), root="0")
    assert country_reports(archive, DAY, {"JA": ("JPN", "Japan")}) == []


def test_gdelt_rejects_a_zip_without_matching_records() -> None:
    data = export(("20261201", "14", "JA", "https://example.com/old-export"))
    with pytest.raises(ValueError, match="no GDELT records"):
        country_reports(data, DAY, {"JA": ("JPN", "Japan")})


def test_refresh_preserves_published_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(daily, "collect", lambda _: [])
    path = daily.refresh(tmp_path, DAY)
    assert json.loads(path.read_text())["briefing"] == {"status": "disabled"}

    def pending(_: date) -> list:
        raise ExportPending()

    monkeypatch.setattr(daily, "collect", pending)
    assert daily.refresh_latest(tmp_path, date(2026, 12, 3)) == path
    assert list(path.parent.glob("*.json")) == [path]


@pytest.mark.parametrize(
    "ids, expected",
    [(["GDELT-1"], "ready"), (["other"], "unavailable"), ([], "no_evidence")],
)
def test_gemini_only_publishes_known_citations(
    monkeypatch: pytest.MonkeyPatch, ids: list[str], expected: str
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test fixture")
    reports = [
        {
            "name": "Japan",
            "evidence": [
                {
                    "id": "GDELT-1",
                    "event_date": "2026-12-02",
                    "category": "Protests",
                    "url": "https://example.com/article?tracking=omit",
                }
            ],
        }
    ]
    model_output = json.dumps(
        {
            "summary": "This free-text claim must never reach the dashboard.",
            "evidence_ids": ids,
        }
    )
    interaction = {
        "status": "completed",
        "steps": [
            {
                "type": "model_output",
                "content": [{"type": "text", "text": model_output}],
            }
        ],
    }

    def fake_request(request, timeout):
        assert timeout == 40
        assert request.get_header("Api-revision") == "2026-05-20"
        data = json.loads(request.data)
        assert data["store"] is False
        assert "test fixture" not in request.full_url
        assert data["response_format"]["schema"]["required"] == ["evidence_ids"]
        evidence = json.loads(data["input"])["evidence"]["GDELT-1"]
        assert evidence["article_domain"] == "example.com"
        assert evidence["article_path"] == "/article"
        assert "tracking" not in data["input"]
        return io.BytesIO(json.dumps(interaction).encode())

    monkeypatch.setattr(gemini, "urlopen", fake_request)
    result = gemini.briefing(DAY.isoformat(), reports)
    assert result["status"] == expected
    if expected == "ready":
        assert (
            result["summary"]
            == "Automated GDELT labels on the selected links: Protests (1)."
        )
