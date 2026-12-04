from __future__ import annotations

from html.parser import HTMLParser
from urllib.parse import urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

PUBLISHERS = {
    "aa.com.tr",
    "aljazeera.com",
    "apnews.com",
    "arabnews.com",
    "bbc.co.uk",
    "bbc.com",
    "euronews.com",
    "hindustantimes.com",
    "japantoday.com",
    "kyivpost.com",
    "livemint.com",
    "pakistantoday.com.pk",
    "punchng.com",
    "reuters.com",
    "straitstimes.com",
    "theguardian.com",
    "timesofindia.indiatimes.com",
}


def allowed_article_url(value: str) -> str | None:
    try:
        url = urlsplit(value)
        host = url.hostname
        if (
            url.scheme == "https"
            and host
            and host.removeprefix("www.") in PUBLISHERS
            and url.netloc.lower() in {host, f"{host}:443"}
            and url.path.strip("/")
        ):
            return urlunsplit(("https", host, url.path, "", ""))
    except ValueError:
        pass
    return None


class WithoutRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class ArticleHead(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.fields: dict[str, str] = {}
        self.finished = False

    def handle_starttag(self, tag, attrs):
        if tag == "body":
            self.finished = True
        if self.finished or tag != "meta":
            return
        values = dict(attrs)
        key = (values.get("property") or values.get("name") or "").lower()
        value = " ".join((values.get("content") or "").split())
        if (
            key in {"og:title", "og:description", "twitter:title", "description"}
            and value
        ):
            self.fields.setdefault(key, value)

    def handle_endtag(self, tag):
        if tag == "head":
            self.finished = True


def read_article(url: str) -> dict[str, str] | None:
    allowed = allowed_article_url(url)
    if allowed is None:
        return None
    request = Request(
        allowed,
        headers={"User-Agent": "GeoRiskDashboard/1.0", "Accept": "text/html"},
    )
    try:
        with build_opener(WithoutRedirects()).open(request, timeout=6) as response:
            if response.headers.get_content_type() != "text/html":
                return None
            content = response.read(384 * 1024)
            encoding = response.headers.get_content_charset() or "utf-8"
        head = ArticleHead()
        head.feed(content.decode(encoding, errors="replace"))
    except (OSError, LookupError, ValueError):
        return None

    headline = head.fields.get("og:title") or head.fields.get("twitter:title")
    description = head.fields.get("og:description") or head.fields.get("description")
    if not headline or not description:
        return None
    return {"headline": headline[:220], "description": description[:380]}
