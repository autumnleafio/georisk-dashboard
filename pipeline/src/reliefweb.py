from __future__ import annotations

import json
import logging
import os
import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

API = "https://api.reliefweb.int/v2/reports"
FIELDS = [
    "title",
    "url",
    "date.original",
    "date.created",
    "source.name",
    "country.iso3",
]


def report_links(items: list[dict]) -> dict[str, list[dict]]:
    by_country = defaultdict(list)
    seen = set()
    for item in items:
        fields = item["fields"]
        link = fields["url"]
        url = urlsplit(link)
        if url.scheme != "https" or url.netloc != "reliefweb.int" or link in seen:
            continue
        seen.add(link)
        published = fields["date"].get("original") or fields["date"]["created"]
        report = {
            "url": link,
            "title": fields["title"][:240],
            "published_date": date.fromisoformat(published[:10]).isoformat(),
            "publishers": [
                source["name"][:120]
                for source in fields.get("source", [])
                if source.get("name")
            ],
        }
        countries = {
            entry["iso3"].upper()
            for entry in fields.get("country", [])
            if entry.get("iso3")
        }
        for iso3 in sorted(countries):
            if re.fullmatch(r"[A-Z]{3}", iso3) and len(by_country[iso3]) < 3:
                by_country[iso3].append(report)
    return dict(by_country)


def humanitarian_context(day: date) -> dict:
    appname = os.getenv("RELIEFWEB_APPNAME", "").strip()
    if not appname:
        return {"status": "disabled"}
    request = Request(
        f"{API}?{urlencode({'appname': appname})}",
        headers={
            "Content-Type": "application/json",
            "User-Agent": "GeoRiskDashboard/1.0",
        },
        data=json.dumps(
            {
                "limit": 250,
                "fields": {"include": FIELDS},
                "sort": ["date.created:desc", "id:desc"],
                "filter": {
                    "operator": "AND",
                    "conditions": [
                        {"field": "status", "value": "published"},
                        {
                            "field": "date.created",
                            "value": {
                                "from": f"{day - timedelta(days=6)}T00:00:00Z",
                                "to": f"{day}T23:59:59.999Z",
                            },
                        },
                    ],
                },
            }
        ).encode(),
    )
    try:
        with urlopen(request, timeout=25) as response:
            content = response.read(1024 * 1024 + 1)
        if len(content) > 1024 * 1024:
            raise ValueError("ReliefWeb response exceeded size limit")
        data = json.loads(content)
        reports = report_links(data["data"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        logging.warning("ReliefWeb context unavailable (%s)", type(exc).__name__)
        return {"status": "unavailable"}
    return {
        "status": "ready",
        "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "by_country": reports,
    }
