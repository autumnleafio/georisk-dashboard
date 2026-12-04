"use client";

import { useState } from "react";
import WorldMapLeaflet from "@/components/WorldMapLeaflet";
import styles from "./DailyRisk.module.css";

type Evidence = {
  id: string;
  event_date: string;
  category: string;
  url: string;
};

type Country = {
  iso3: string;
  name: string;
  report_count: number;
  event_group_count?: number;
  evidence: Evidence[];
};

type Verdict = "supported" | "contradicted" | "insufficient";
type Assessment = Record<"category" | "location" | "event_date", Verdict>;
type ReliefReport = {
  url: string;
  title: string;
  published_date: string;
  publishers: string[];
};

const verdictLabel: Record<Verdict, string> = {
  supported: "supported",
  contradicted: "contradicted",
  insufficient: "unclear",
};

export type DailySnapshot = {
  as_of: string;
  updated_at: string;
  source_url: string;
  countries: Country[];
  coverage?: {
    missing_last_7_days: string[];
    baseline_days: number;
    baseline_median: Record<string, number>;
  };
  reliefweb?:
    | {
        status: "ready";
        checked_at: string;
        by_country: Record<string, ReliefReport[]>;
      }
    | { status: "disabled" | "unavailable" };
  briefing: {
    article_metadata_count?: number;
    assessments?: Record<string, Assessment>;
  } & (
    | {
        status: "ready";
        model: string;
        summary: string;
        evidence_ids: string[];
      }
    | { status: "disabled" | "no_evidence" | "unavailable" }
  );
};

const timestamp = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "UTC",
});

function evidenceLink(item: Evidence, assessment?: Assessment) {
  const domain = new URL(item.url).hostname.replace(/^www\./, "");
  return (
    <li key={item.id}>
      <a href={item.url} target="_blank" rel="noopener noreferrer">
        {item.category} · {item.event_date} · {domain}
      </a>
      {assessment && (
        <small className={styles.assessment}>
          Category {verdictLabel[assessment.category]} · Location{" "}
          {verdictLabel[assessment.location]} · Event date{" "}
          {verdictLabel[assessment.event_date]}
        </small>
      )}
    </li>
  );
}

export default function DailyRisk({
  snapshot,
  stale,
}: {
  snapshot: DailySnapshot;
  stale: boolean;
}) {
  const [selected, setSelected] = useState(snapshot.countries[0]?.iso3 ?? "");
  const country = snapshot.countries.find((entry) => entry.iso3 === selected);
  const evidence = new Map(
    snapshot.countries.flatMap((entry) =>
      entry.evidence.map((item) => [item.id, item] as const),
    ),
  );
  const { briefing, coverage, reliefweb } = snapshot;
  const median = coverage?.baseline_median[selected];
  const change =
    country && median != null ? country.report_count - median : null;
  const humanitarianReports =
    reliefweb?.status === "ready" ? (reliefweb.by_country[selected] ?? []) : [];
  const mapData = snapshot.countries.map((entry) => ({
    ...entry,
    risk_score:
      entry.report_count >= 50 ? 75 : entry.report_count >= 10 ? 50 : 25,
  }));

  return (
    <section className={styles.section}>
      <div className={styles.heading}>
        <div>
          <h2>Daily risk watch</h2>
          <p>
            Conflict and unrest in monitored news coverage from{" "}
            <a href={snapshot.source_url}>GDELT</a>.
          </p>
        </div>
        <div className={styles.date}>
          <strong>
            <time dateTime={snapshot.as_of}>{snapshot.as_of}</time> UTC export
          </strong>
          <span>
            Updated{" "}
            <time dateTime={snapshot.updated_at}>
              {timestamp.format(new Date(snapshot.updated_at))} UTC
            </time>
          </span>
        </div>
      </div>

      {stale && (
        <p role="status">
          The latest available export is more than two UTC days old.
        </p>
      )}
      {coverage && coverage.missing_last_7_days.length > 0 && (
        <p className={styles.muted}>
          No local export for {coverage.missing_last_7_days.join(", ")} (UTC,
          past seven days).
        </p>
      )}
      {briefing.status === "ready" && (
        <div className={styles.briefing}>
          <h3>Gemini source picks</h3>
          {briefing.article_metadata_count != null && (
            <p>
              Gemini screened {briefing.article_metadata_count} headlines and
              descriptions for matches with the GDELT labels and locations
              {briefing.assessments ? ", including the event dates." : "."}
            </p>
          )}
          <p>{briefing.summary} Check the linked articles for details.</p>
          <ul>
            {briefing.evidence_ids.map((id) => {
              const item = evidence.get(id);
              return item ? evidenceLink(item) : null;
            })}
          </ul>
        </div>
      )}
      {briefing.status === "no_evidence" && (
        <p className={styles.muted}>
          {briefing.assessments
            ? `None of the ${briefing.article_metadata_count} reviewed links supported the category, location, and event date together.`
            : "Gemini found no source picks in the available article metadata."}
        </p>
      )}
      {briefing.status === "unavailable" && (
        <p className={styles.muted}>
          Gemini source picks are unavailable for this export.
        </p>
      )}

      <div className={styles.layout}>
        <WorldMapLeaflet
          countries={mapData}
          heightPx={505}
          showReports
          onSelectCountry={setSelected}
        />
        <aside className={styles.reports}>
          <h3>Reports by country</h3>
          {country ? (
            <>
              <label htmlFor="daily-country">Select country or territory</label>
              <select
                id="daily-country"
                value={selected}
                onChange={(event) => setSelected(event.target.value)}
              >
                {snapshot.countries.map((entry) => (
                  <option key={entry.iso3} value={entry.iso3}>
                    {entry.name} ({entry.report_count})
                  </option>
                ))}
              </select>
              <p>
                <strong>{country.report_count.toLocaleString("en-US")}</strong>{" "}
                distinct article links in the export.
              </p>
              {country.event_group_count != null && (
                <p>
                  <strong>
                    {country.event_group_count.toLocaleString("en-US")}
                  </strong>{" "}
                  groups of related reports based on the GDELT event details.
                </p>
              )}
              {coverage && (
                <p className={styles.muted}>
                  {median != null ? (
                    <>
                      Typical volume: {median.toLocaleString("en-US")} links per
                      export (median of {coverage.baseline_days} available days
                      in the previous 28).
                      {change !== null &&
                        change !== 0 &&
                        ` This export has ${Math.abs(change).toLocaleString("en-US")} ${change > 0 ? "more" : "fewer"} links.`}
                    </>
                  ) : (
                    `Collecting history for comparison (${coverage.baseline_days} available days in the previous 28; 14 needed).`
                  )}
                </p>
              )}
              <h4>Example source links</h4>
              <ul>
                {country.evidence.map((item) =>
                  evidenceLink(item, briefing.assessments?.[item.id]),
                )}
              </ul>
              {humanitarianReports.length > 0 &&
                reliefweb?.status === "ready" && (
                  <>
                    <h4>Humanitarian updates from ReliefWeb</h4>
                    <p className={styles.muted}>
                      Checked{" "}
                      <time dateTime={reliefweb.checked_at}>
                        {timestamp.format(new Date(reliefweb.checked_at))} UTC
                      </time>
                    </p>
                    <ul>
                      {humanitarianReports.map((report) => (
                        <li key={report.url}>
                          <a
                            href={report.url}
                            target="_blank"
                            rel="noopener noreferrer"
                          >
                            {report.title}
                          </a>
                          <small className={styles.assessment}>
                            {[report.published_date, ...report.publishers].join(
                              " · ",
                            )}
                          </small>
                        </li>
                      ))}
                    </ul>
                  </>
                )}
              {reliefweb?.status === "unavailable" && (
                <p className={styles.muted}>
                  ReliefWeb updates are temporarily unavailable.
                </p>
              )}
            </>
          ) : (
            <p>No matching article links in this export.</p>
          )}
        </aside>
      </div>
      <p className={styles.muted}>
        Colors show article counts for threats, protests, coercion and conflict.
        Media coverage varies by location, and automated event codes can be
        wrong. Use the article links to check the underlying reports. Country
        codes from <a href="https://www.geonames.org/export/">GeoNames</a>.
      </p>
    </section>
  );
}
