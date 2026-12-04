# Daily risk watch

Start the dashboard with `docker compose up -d --build` and open
<http://127.0.0.1:3000>. Compose binds the dashboard and API ports to the
host's loopback address for use on the same machine. Docker must remain
running for automatic updates.
The pipeline checks for the preceding UTC day's GDELT export on startup and
every 30 minutes. Published days are skipped. If yesterday's export has yet
to appear, the pipeline also checks the day before. An unsuccessful refresh
leaves the most recent complete snapshot available to the dashboard.

Snapshots are stored under `data/daily-risk/`. The API serves the latest
snapshot at `/daily-risk` and a specific snapshot at
`/daily-risk?as_of=YYYY-MM-DD`. With the pipeline container running, the following
command imports a specific export.

```sh
docker compose exec pipeline python -m src.daily --as-of YYYY-MM-DD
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

Set `GEMINI_API_KEY` in the shell or the project's ignored `.env` before
starting Compose. The pipeline asks `gemini-3.1-flash-lite` to select source
links for human review once per new snapshot. Set `GEMINI_MODEL` to override
the model. The request includes coded event dates, country names, categories,
article domains and paths, and evidence IDs drawn from the export. The
dashboard lists validated IDs and summarizes their automated GDELT labels
using the original records. Check the articles to verify each label and
location. A missing key or failed model request does not prevent the daily
map from updating.

- [Gemini structured output](https://aistudio.google.com/docs/structured-output)
- [Gemini 3.1 Flash-Lite](https://aistudio.google.com/docs/models/gemini-3.1-flash-lite)
