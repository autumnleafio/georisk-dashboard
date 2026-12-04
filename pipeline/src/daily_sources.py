from __future__ import annotations

import io
import zipfile
from collections import defaultdict
from datetime import date
from urllib.error import HTTPError
from urllib.parse import unquote_plus, urlsplit, urlunsplit
from urllib.request import Request, urlopen

GDELT_EXPORT = "https://data.gdeltproject.org/events/{day}.export.CSV.zip"
GEONAMES = "https://download.geonames.org/export/dump/countryInfo.txt"
CATEGORIES = {
    "13": "Threats",
    "14": "Protests",
    "15": "Military posturing",
    "16": "Reduced relations",
    "17": "Coercion",
    "18": "Assaults",
    "19": "Fighting",
    "20": "Mass violence",
}

SPORTS_HOSTS = {
    "bleacherreport.com",
    "espn.com",
    "goal.com",
    "skysports.com",
    "sports.yahoo.com",
    "thehardtackle.com",
}
SPORTS_SECTIONS = {"football", "soccer", "sport", "sports"}
TRACKING_PARAMETERS = {"fbclid", "gclid", "msclkid"}


class ExportPending(Exception):
    pass


def download(url: str, limit: int) -> bytes:
    request = Request(url, headers={"User-Agent": "GeoRiskDashboard/1.0"})
    with urlopen(request, timeout=45) as response:
        data = response.read(limit + 1)
    if not data or len(data) > limit:
        raise ValueError("Download was empty or exceeded its size limit")
    return data


def country_codes(data: bytes) -> dict[str, tuple[str, str]]:
    countries = {}
    for line in data.decode().splitlines():
        if not line or line.startswith("#"):
            continue
        columns = line.split("\t")
        if len(columns) >= 5 and len(columns[1]) == 3 and len(columns[3]) == 2:
            countries[columns[3]] = (columns[1], columns[4])
    if not countries:
        raise ValueError("No country codes in the GeoNames response")
    return countries


def article_url(value: str) -> str | None:
    try:
        url = urlsplit(value)
        if (
            url.scheme in {"http", "https"}
            and url.hostname
            and "@" not in url.netloc
            and "\\" not in url.netloc
            and not any(char.isspace() for char in url.netloc)
        ):
            port = url.port
            host = url.hostname.removeprefix("www.")
            if host in SPORTS_HOSTS or SPORTS_SECTIONS.intersection(
                url.path.lower().split("/")
            ):
                return None
            if port is None or 0 < port <= 65535:
                return urlunsplit((url.scheme, url.netloc, url.path, url.query, ""))
    except ValueError:
        pass
    return None


def article_identity(link: str) -> str:
    url = urlsplit(link)
    query = []
    for parameter in url.query.split("&"):
        name = unquote_plus(parameter.partition("=")[0]).lower()
        if name and not name.startswith("utm_") and name not in TRACKING_PARAMETERS:
            query.append(parameter)
    return urlunsplit((url.scheme, url.netloc, url.path, "&".join(query), ""))


def event_identity(fields: list[str], link: str) -> tuple[str, ...]:
    # Merge distinct links only when the full event code, day, city or
    # landmark, and both named actors agree.
    actors = tuple(" ".join(fields[index].casefold().split()) for index in (6, 16))
    if (
        fields[49] in {"3", "4"}
        and fields[55]
        and fields[26].startswith(fields[28])
        and all(actors)
    ):
        return ("event", fields[1], fields[26], fields[55], *actors)
    return ("article", article_identity(link))


def country_reports(
    archive_data: bytes, day: date, countries: dict[str, tuple[str, str]]
) -> list[dict]:
    export_day = day.strftime("%Y%m%d")
    # GDELT 1.0 columns are zero-indexed here. DATEADDED is the date of
    # inclusion in the daily export. SQLDATE is the date of the coded event.
    reports: dict[str, dict[str, tuple[str, str, str, tuple[str, ...]]]] = defaultdict(
        dict
    )
    matched_export = False
    with zipfile.ZipFile(io.BytesIO(archive_data)) as archive:
        member = archive.getinfo(f"{export_day}.export.CSV")
        if member.file_size > 160 * 1024 * 1024:
            raise ValueError("GDELT export exceeds the uncompressed size limit")
        with archive.open(member) as rows:
            for row in rows:
                fields = (
                    row.decode("utf-8", errors="replace").rstrip("\r\n").split("\t")
                )
                if len(fields) != 58 or fields[56] != export_day:
                    continue
                matched_export = True
                category, country_code = fields[28], fields[51]
                if (
                    fields[25] != "1"
                    or category not in CATEGORIES
                    or country_code not in countries
                ):
                    continue
                link = article_url(fields[57])
                if link is None:
                    continue
                event = (category, fields[1], fields[0], event_identity(fields, link))
                previous = reports[country_code].get(link)
                if previous is None or event > previous:
                    reports[country_code][link] = event

    if not matched_export:
        raise ValueError(f"Export contains no GDELT records added on {day}")

    results = []
    for country_code, linked_reports in reports.items():
        iso3, name = countries[country_code]
        ranked = sorted(
            linked_reports.items(),
            key=lambda entry: (entry[1][:3], entry[0]),
            reverse=True,
        )
        articles = {}
        for link, event in ranked:
            articles.setdefault(article_identity(link), (link, event))
        groups = {}
        for link, event in articles.values():
            groups.setdefault(event[3], (link, event))
        examples = list(groups.values())[:4]
        results.append(
            {
                "iso3": iso3,
                "name": name,
                "report_count": len(linked_reports),
                "event_group_count": len(groups),
                "evidence": [
                    {
                        "id": f"GDELT-{event_id}",
                        "event_date": f"{event_day[:4]}-{event_day[4:6]}-{event_day[6:8]}",
                        "category": CATEGORIES[category],
                        "url": link,
                    }
                    for link, (category, event_day, event_id, _) in examples
                ],
            }
        )
    return sorted(results, key=lambda item: (-item["report_count"], item["iso3"]))


def collect(day: date) -> list[dict]:
    export = GDELT_EXPORT.format(day=day.strftime("%Y%m%d"))
    try:
        archive = download(export, limit=32 * 1024 * 1024)
    except HTTPError as exc:
        if exc.code == 404:
            raise ExportPending(f"GDELT has not published the {day} export") from exc
        raise
    return country_reports(archive, day, country_codes(download(GEONAMES, 256 * 1024)))
