# Daily risk watch

The scheduled GitHub Actions workflow collects GDELT data at 14:23 UTC
(23:23 in Tokyo) and commits new daily JSON snapshots to this repository's
default branch. GitHub may delay a scheduled run. An operator can run the Daily
risk data workflow manually to import a specific UTC date.

Start the dashboard with `docker compose up -d --build` and open
<http://127.0.0.1:3000>. Compose runs a one-time sync from GitHub before the API
starts. The Mac keeps downloaded snapshots under `data/synced-daily-risk/`.
The public repository stores the source copies under `data/daily-risk/`.
Compose binds the dashboard and API ports to the host's loopback address.
If the sync fails, the dashboard
can use the snapshots already on disk.

To fetch new snapshots while the dashboard is running, use
`docker compose run --rm snapshot-sync` and refresh the dashboard.

The API serves the latest snapshot at `/daily-risk` and a specific snapshot
at `/daily-risk?as_of=YYYY-MM-DD`.

## What the map measures

Each export contains events newly coded by GDELT on the stated UTC day. The
reported events can have earlier dates. The daily map counts distinct article
URLs in CAMEO categories 13–20 by GDELT's action location, using GeoNames to
convert the country code. It uses GDELT's lead-event flag and excludes a
limited set of sports domains and sections. It groups counts into 1–9,
10–49, and 50 or more links. Gray indicates no mapped links in the selected export. The country
panel shows up to four examples, favoring the higher-numbered categories and
newer event dates. Media coverage, repeated coverage of the same event, and
automated classification and geocoding affect the counts. Use the example links to inspect the underlying
reports. The previous historical index is also shown if a curated snapshot
exists.

- [GDELT daily exports and codebook](https://www.gdeltproject.org/data.html)
- [GeoNames country data](https://www.geonames.org/export/)

## Optional Gemini source selection

Set the Actions repository secret `GEMINI_API_KEY` to enable article screening.
The daily job retrieves headlines and descriptions from up to 16 links from
supported publishers, then asks `gemini-3.1-flash-lite` to select examples whose
metadata supports the GDELT category and location. Fighting candidates need
a clear headline reference to armed action or a blockade. The dashboard shows
the selected links and their original automated labels. Published snapshots
contain the selection and labels. Publisher descriptions and headlines stay
out of the snapshot. The screening covers a sample of links. Check the
linked articles before drawing conclusions about individual events.
The map continues to update if the key or source metadata is unavailable.

- [Gemini structured output](https://aistudio.google.com/docs/structured-output)
- [Gemini 3.1 Flash-Lite](https://aistudio.google.com/docs/models/gemini-3.1-flash-lite)
