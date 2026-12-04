from __future__ import annotations

import io
import json
import zipfile
from datetime import date
from pathlib import Path

import pytest

from src import daily, gemini
from src.article_metadata import ArticleHead, allowed_article_url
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
                    "url": "https://www.reuters.com/asia/article?tracking=omit",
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
        assert evidence["headline"] == "Residents protest in Tokyo"
        assert evidence["description"] == "A march took place outside city hall."
        assert "tracking" not in data["input"]
        assert "reuters.com" not in data["input"]
        return io.BytesIO(json.dumps(interaction).encode())

    def fake_article(url: str) -> dict[str, str]:
        assert url == "https://www.reuters.com/asia/article"
        return {
            "headline": "Residents protest in Tokyo",
            "description": "A march took place outside city hall.",
        }

    monkeypatch.setattr(gemini, "read_article", fake_article)
    monkeypatch.setattr(gemini, "urlopen", fake_request)
    result = gemini.briefing(DAY.isoformat(), reports)
    assert result["status"] == expected
    if expected == "ready":
        assert (
            result["summary"]
            == "Automated GDELT labels on the selected links: Protests (1)."
        )


def test_article_metadata_comes_from_the_publisher_head() -> None:
    head = ArticleHead()
    head.feed(
        '<head><meta property="og:title" content="Actors arrive for a film launch">'
        '<meta name="description" content=" A new film &amp; its cast. "></head>'
        '<body><meta property="og:title" content="Wrong field"></body>'
    )
    assert head.fields == {
        "og:title": "Actors arrive for a film launch",
        "description": "A new film & its cast.",
    }
    assert allowed_article_url("https://www.reuters.com/news?a=1#b") == (
        "https://www.reuters.com/news"
    )
    assert allowed_article_url("https://www.reuters.com:8555/news") is None
    assert allowed_article_url("https://elsewhere.example/news") is None


def test_existing_gdelt_snapshot_gets_gemini_selection_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(daily, "collect", lambda _: [])
    path = daily.refresh(tmp_path, DAY)
    original = json.loads(path.read_bytes())

    def no_new_download(_: date) -> list:
        pytest.fail("Existing GDELT records must be reused")

    requested = []

    def pick_sources(day: str, countries: list) -> dict:
        requested.append(day)
        assert countries == original["countries"]
        return {"status": "no_evidence"}

    monkeypatch.setenv("GEMINI_API_KEY", "test fixture")
    monkeypatch.setattr(daily, "collect", no_new_download)
    monkeypatch.setattr(daily, "briefing", pick_sources)
    daily.refresh(tmp_path, DAY)
    daily.refresh(tmp_path, DAY)
    assert requested == [DAY.isoformat()]
    assert json.loads(path.read_bytes()) == {
        **original,
        "briefing": {"status": "no_evidence", "review_version": gemini.REVIEW_VERSION},
    }


def test_fighting_requires_armed_action_in_the_headline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def article(url: str) -> dict[str, str]:
        if url.endswith("/arrests"):
            return {
                "headline": "Group says authorities arrest six women",
                "description": "A series of arrests.",
            }
        return {
            "headline": "Drone strike hits Ukrainian city",
            "description": "Officials report the strike in Kyiv.",
        }

    monkeypatch.setattr(gemini, "read_article", article)
    reports = [
        {
            "name": "Ukraine",
            "evidence": [
                {
                    "id": tag,
                    "url": f"https://www.reuters.com/world/{tag}",
                    "category": "Fighting",
                    "event_date": "2026-12-02",
                }
                for tag in ("arrests", "strike")
            ],
        }
    ]
    assert list(gemini.candidate_metadata(reports)) == ["strike"]
