# Daily risk watch

The GitHub Actions workflow checks GDELT daily at 14:23 UTC (23:23 in Tokyo)
and checks again at 20:47 UTC (05:47 the next morning in Tokyo). It looks for
yesterday's UTC export and can fill gaps in the two preceding days. A later
check reuses existing snapshots. GitHub may delay a scheduled run. An operator
can run the Daily risk data workflow manually to import a specific UTC date.

Start the dashboard with `docker compose up -d --build` and open
<http://127.0.0.1:3000>. Compose runs a one-time sync from GitHub before the API
starts. The Mac keeps downloaded snapshots under `data/synced-daily-risk/`.
The public repository stores the source copies under `data/daily-risk/`.
Compose binds the dashboard and API ports to the host's loopback address.
If the sync fails, the dashboard can use the snapshots already on disk.

To fetch new snapshots while the dashboard is running, use
`docker compose run --rm snapshot-sync` and refresh the dashboard.

The API serves the latest snapshot at `/daily-risk` and a specific snapshot
at `/daily-risk?as_of=YYYY-MM-DD`.

## What the map measures

Each export contains events newly coded by GDELT on that UTC day. The reported
events can have earlier dates. The daily map counts distinct article URLs in
CAMEO categories 13–20 by GDELT's action location, using GeoNames to convert
the country code. The collector uses GDELT's lead-event flag and excludes a
limited set of sports domains and sections. Map colors represent 1–9, 10–49,
and 50 or more links. Gray indicates no mapped links in the selected export.

The country panel also estimates groups of related reports. It merges URLs
that differ only in common tracking parameters. It groups different links
when GDELT gives them the same event day, full CAMEO code, city or landmark,
and both named actors. Each of the four examples represents a distinct group.
Imperfect source coding can split related reports or merge distinct events.
Older snapshots can still be opened and may lack these counts.

The dashboard lists UTC days without a local export for the past week. Once
at least 14 of the previous 28 exports are available, the country panel shows
the median number of links for that country and compares the current count to
it. Days with unavailable snapshots are excluded. An available snapshot with
no links mapped to the country contributes zero. This comparison describes
changes in coverage. Both the map and the comparison depend on where and how
often the media report, and on GDELT classification and geocoding. The separate
historical index appears if a curated snapshot exists.

- [GDELT daily exports and codebook](https://www.gdeltproject.org/data.html)
- [GeoNames country data](https://www.geonames.org/export/)

## Optional Gemini source review

Set the Actions repository secret `GEMINI_API_KEY` to screen a sample for the
newest available export. The daily job retrieves headlines and descriptions
from up to 16 links from supported publishers, sampling across countries.
`gemini-3.1-flash-lite` assesses the label, action location, and actual event
date for each candidate. Fighting candidates need a clear headline reference
to armed action or a blockade. Gemini can mark each criterion as supported,
contradicted, or unclear. A supported or contradicted verdict requires a short
excerpt present in the fetched metadata. A location match requires the
country name in the excerpt, and an event date match requires an explicit
calendar date with a year. The top picks must have support for all three
criteria. Publisher headlines, descriptions, and excerpts stay out
of the snapshot. The assessments and selected links are published. They can
help readers choose what to inspect in the linked articles.

The daily map works when the key or article metadata is unavailable.

- [Gemini structured output](https://aistudio.google.com/docs/structured-output)
- [Gemini 3.1 Flash-Lite](https://aistudio.google.com/docs/models/gemini-3.1-flash-lite)

## Optional ReliefWeb context

Request a read-access `appname` from ReliefWeb and set it as the Actions
repository secret `RELIEFWEB_APPNAME`. Newly collected daily snapshots can
then include humanitarian report links from the seven days ending on the
export date. Each country panel shows up to three links from the latest 250
published results, with the organization, report date, and collection time.
The public JSON contains only link metadata. The full reports and attachments
remain on ReliefWeb and the publishers' sites. These links provide context in
the country panel. Their availability has no effect on the GDELT counts.

- [ReliefWeb API and appname request](https://apidoc.reliefweb.int/)
- [ReliefWeb report fields](https://apidoc.reliefweb.int/read/resources/reports/)
