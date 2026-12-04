# GeoRisk Dashboard

GeoRisk is a local dashboard for following reports of conflict and unrest
around the world.

## What it shows

- A world map colored by the number of distinct article links associated with
  each country or territory in the latest available daily export.
- A country panel with example reports, their dates, and links to the
  source articles. Select a colored country on the map or use the country
  dropdown to see its reports.
- Gemini source picks, when available. Gemini compares a sample of publisher
  headlines and descriptions with the event categories and locations assigned
  by GDELT.

The map measures how much coverage GDELT recorded. Media coverage, geocoding,
and automated classification can affect the counts. The displayed day is the
UTC export date, and the events it contains may have occurred earlier.

## Run locally

Start Docker Desktop or a Docker Engine with Compose, then run the following
commands. If you already have the repository, run the last command from its
root directory.

```bash
git clone https://github.com/autumnleafio/georisk-dashboard.git
cd georisk-dashboard
docker compose up -d --build
```

Open [GeoRisk on localhost](http://127.0.0.1:3000/). Startup copies the
published daily snapshots to `data/synced-daily-risk/`. The viewer works
without a Gemini API key.

To fetch the newest available snapshot while the dashboard is running, run
`docker compose run --rm snapshot-sync` and refresh the page. To stop the
dashboard, run `docker compose down`.

## Data sources

- GDELT 1.0 provides the daily event records, their coded locations, and links
  to the articles. GeoRisk uses CAMEO categories 13–20 for the daily map.
  [GDELT daily exports](https://data.gdeltproject.org/events/)
- GeoNames provides the conversion from GDELT's country codes to ISO
  three-letter codes. [GeoNames country data](https://www.geonames.org/export/)
- The linked publishers provide the headlines and descriptions used for
  Gemini screening. The selected links point back to those publishers.
- OpenStreetMap provides the background map tiles.
  [OpenStreetMap attribution](https://www.openstreetmap.org/copyright)

GitHub Actions is scheduled to collect data at 14:23 UTC (23:23 in Tokyo) and
publish the JSON snapshots in [`data/daily-risk/`](data/daily-risk/). See the
[operating guide](docs/daily-risk.md) for the counting method, Gemini
configuration, and API endpoints.

If curated snapshots are available under `data/curated/`, the dashboard
also displays a historical index based on [World Bank indicators](https://datahelpdesk.worldbank.org/knowledgebase/articles/889392-about-the-indicators-api-documentation),
[UCDP conflict data](https://ucdp.uu.se/), and
[MITRE ATT&CK group data](https://attack.mitre.org/groups/).
