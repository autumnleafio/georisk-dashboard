from __future__ import annotations

import io
import json
import zipfile
from datetime import date
from pathlib import Path

import pytest

from src import daily, gemini, reliefweb
from src.article_metadata import ArticleHead, allowed_article_url
from src.daily_sources import ExportPending, country_reports

DAY = date(2026, 12, 2)


def export(
    *records: tuple[str, str, str, str], root: str = "1", city: str = ""
) -> bytes:
    buffer = io.BytesIO()
    lines = []
    for number, (added, category, country, url) in enumerate(records):
        fields = [""] * 58
        fields[0], fields[1], fields[25] = str(number), "20261130", root
        fields[28], fields[51], fields[56], fields[57] = category, country, added, url
        if city:
            fields[6], fields[16], fields[26] = "Residents", "Police", category + "0"
            fields[49], fields[55] = "4", city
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


def test_related_reports_require_specific_event_details() -> None:
    records = [
        ("20261202", "14", "JA", "https://example.com/one?utm_source=feed"),
        ("20261202", "14", "JA", "https://example.com/one?utm_source=share"),
        ("20261202", "14", "JA", "https://another.example/news"),
        ("20261202", "17", "JA", "https://example.com/two"),
    ]
    country = {"JA": ("JPN", "Japan")}
    specific = country_reports(export(*records, city="city1"), DAY, country)[0]
    uncertain = country_reports(export(*records), DAY, country)[0]
    assert specific["report_count"] == uncertain["report_count"] == 4
    assert specific["event_group_count"] == len(specific["evidence"]) == 2
    assert uncertain["event_group_count"] == len(uncertain["evidence"]) == 3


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
    "identifier, date_check, location, status",
    [
        ("GDELT-1", "on December 2, 2026", "Tokyo, Japan", "ready"),
        ("other", "on December 2, 2026", "Tokyo, Japan", "unavailable"),
        ("GDELT-1", "", "Tokyo, Japan", "no_evidence"),
        ("GDELT-1", "on December 2", "Tokyo, Japan", "no_evidence"),
        ("GDELT-1", "on December 2, 2026", "Tokyo", "no_evidence"),
        ("GDELT-1", "on December 2, 2026", "Osaka", "no_evidence"),
        ("GDELT-1", "in June 2024", "Tokyo, Japan", "no_evidence"),
    ],
)
def test_gemini_requires_source_excerpts_for_each_dimension(
    monkeypatch: pytest.MonkeyPatch,
    identifier: str,
    date_check: str,
    location: str,
    status: str,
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
            "assessments": [
                {
                    "id": identifier,
                    "category": {
                        "verdict": "supported",
                        "excerpt": "Residents protest",
                    },
                    "location": {"verdict": "supported", "excerpt": location},
                    "event_date": {"verdict": "supported", "excerpt": date_check},
                }
            ],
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
        assert data["response_format"]["schema"]["required"] == ["assessments"]
        evidence = json.loads(data["input"])["evidence"]["GDELT-1"]
        assert evidence["headline"] == "Residents protest in Tokyo, Japan"
        assert (
            evidence["description"]
            == "A march took place outside city hall on December 2, 2026. An earlier rally happened in June 2024."
        )
        assert "tracking" not in data["input"]
        assert "reuters.com" not in data["input"]
        return io.BytesIO(json.dumps(interaction).encode())

    def fake_article(url: str) -> dict[str, str]:
        assert url == "https://www.reuters.com/asia/article"
        return {
            "headline": "Residents protest in Tokyo, Japan",
            "description": "A march took place outside city hall on December 2, 2026. An earlier rally happened in June 2024.",
        }

    monkeypatch.setattr(gemini, "read_article", fake_article)
    monkeypatch.setattr(gemini, "urlopen", fake_request)
    result = gemini.briefing(DAY.isoformat(), reports)
    assert result["status"] == status
    if status != "unavailable":
        assert "excerpt" not in json.dumps(result)
        assert result["assessments"]["GDELT-1"] == {
            "category": "supported",
            "location": "supported" if location == "Tokyo, Japan" else "insufficient",
            "event_date": "supported"
            if date_check == "on December 2, 2026"
            else "insufficient",
        }
    if status == "ready":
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


def test_catch_up_reviews_only_newest_day(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reviewed = []
    monkeypatch.setattr(daily, "collect", lambda _: [])
    monkeypatch.setattr(
        daily,
        "briefing",
        lambda day, _: (reviewed.append(day) or {"status": "disabled"}),
    )
    monkeypatch.delenv("RELIEFWEB_APPNAME", raising=False)
    newest = daily.refresh_latest(tmp_path, DAY)
    assert newest.name == "2026-12-02.json"
    assert sorted(path.name for path in newest.parent.glob("*.json")) == [
        "2026-11-30.json",
        "2026-12-01.json",
        "2026-12-02.json",
    ]
    assert reviewed == ["2026-12-02"]


def test_reliefweb_stores_only_country_report_links(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("RELIEFWEB_APPNAME", "fixture app")
    response = {
        "data": [
            {
                "fields": {
                    "url": "https://reliefweb.int/report/japan/situation-report",
                    "title": "Situation report",
                    "date": {"original": "2026-12-01T10:00:00+00:00"},
                    "country": [{"iso3": "JPN"}, {"name": "World"}],
                    "source": [{"name": "Example agency"}],
                    "body": "The report text must stay out of any public snapshot.",
                }
            },
            {
                "fields": {
                    "url": "https://elsewhere.example/news",
                    "title": "Untrusted link",
                }
            },
        ]
    }

    def request(request, timeout):
        assert (
            request.full_url
            == "https://api.reliefweb.int/v2/reports?appname=fixture+app"
        )
        assert request.get_method() == "POST"
        assert timeout == 25
        assert "2026-11-26" in request.data.decode()
        return io.BytesIO(json.dumps(response).encode())

    monkeypatch.setattr(reliefweb, "urlopen", request)
    result = reliefweb.humanitarian_context(DAY)
    assert result["status"] == "ready"
    assert result["by_country"] == {
        "JPN": [
            {
                "url": "https://reliefweb.int/report/japan/situation-report",
                "title": "Situation report",
                "published_date": "2026-12-01",
                "publishers": ["Example agency"],
            }
        ]
    }
    assert "fixture app" not in json.dumps(result)
