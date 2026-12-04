# Daily risk watch

The scheduled GitHub Actions workflow collects GDELT data at 14:23 UTC
(23:23 in Tokyo) and commits new daily JSON snapshots to this repository's
default branch. GitHub may delay a scheduled run. An operator can run the Daily
risk data workflow manually to import a specific UTC date.

Start the dashboard with `docker compose up -d --build` and open
<http://127.0.0.1:3000>. Compose runs a one-time sync from GitHub before the API
starts. Snapshots are kept under `data/daily-risk/`. Compose binds the dashboard
and API ports to the host's loopback address. If the sync fails, the dashboard
can use the snapshots already on disk.

To fetch new snapshots while the dashboard is running, use
`docker compose run --rm snapshot-sync` and refresh the dashboard.

The API serves the latest snapshot at `/daily-risk` and a specific snapshot
at `/daily-risk?as_of=YYYY-MM-DD`. You can also run the optional local collector
with `docker compose --profile local-collector up -d --build pipeline`. It
checks for missing daily exports every 30 minutes while Docker is running.
The following command imports a specific UTC date locally.

```sh
docker compose --profile local-collector run --rm pipeline python -m src.daily --as-of YYYY-MM-DD
```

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

The GitHub workflow collects GDELT data. For local Gemini source selection,
set `GEMINI_API_KEY` in the shell or the project's ignored `.env` before running
the local collector. The collector adds selections to new local snapshots. The pipeline asks `gemini-3.1-flash-lite` to select source
links for human review once per new snapshot. Set `GEMINI_MODEL` to override
the model. The request includes coded event dates, country names, categories,
article domains and paths, and evidence IDs drawn from the export. The
dashboard lists validated IDs and summarizes their automated GDELT labels
using the original records. Check the articles to verify each label and
location. A missing key or failed model request does not prevent the daily
map from updating.

- [Gemini structured output](https://aistudio.google.com/docs/structured-output)
- [Gemini 3.1 Flash-Lite](https://aistudio.google.com/docs/models/gemini-3.1-flash-lite)
