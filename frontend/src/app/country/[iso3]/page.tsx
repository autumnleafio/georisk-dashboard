import Link from "next/link";

import styles from "./country.module.css";

/**
 * Country detail shape returned by the current API.
 * NOTE:
 * - The API does NOT return `latest.*` or `timeseries` yet.
 * - It returns:
 *   {
 *     iso3,
 *     name,
 *     score: { total, base, event, cyber, weights },
 *     confidence,
 *     coverage,
 *     notes
 *   }
 */
type CountryDetail = {
  iso3: string;
  name: string;
  score?: {
    total?: number;
    base?: number;
    event?: number;
    cyber?: number;
  };
  confidence?: number;
  notes?: string;
  indicators?: {
    gdp_current_usd?: number | null;
    population?: number | null;
    gdp_per_capita?: number | null;
    gdp_year?: number | null;
    population_year?: number | null;
  };
  event_summary?: {
    count?: number | null;
    fatalities?: number | null;
    type_counts?: Record<string, number> | null;
    fatality_mode?: string | null;
    fatality_scale?: number | null;
  };
  cyber_summary?: {
    count?: number | null;
    groups?: string[] | null;
  };
};

type CountrySeriesPoint = {
  as_of: string;
  total?: number | null;
  base?: number | null;
  event?: number | null;
  confidence?: number | null;
};

type TimeseriesOptions = {
  limit?: number;
  start?: string;
  end?: string;
  interval?: string;
};

type NewsItem = {
  iso3: string;
  country: string;
  date: string;
  headline: string;
  source?: string;
  type_of_violence?: number | null;
};

function apiBase(): string {
  // Server-side fetch inside Docker uses INTERNAL_API_BASE if available
  return (
    process.env.INTERNAL_API_BASE ??
    process.env.NEXT_PUBLIC_API_BASE ??
    "http://localhost:8000"
  );
}

async function getCountry(iso3: string): Promise<CountryDetail | null> {
  const base = apiBase();
  const res = await fetch(`${base}/countries/${iso3}`, { cache: "no-store" });

  if (res.status === 404) return null;

  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`Failed to fetch country ${iso3}: ${res.status} ${text}`);
  }

  return res.json();
}

async function getCountryTimeseries(
  iso3: string,
  options: TimeseriesOptions = {},
): Promise<CountrySeriesPoint[]> {
  const base = apiBase();
  const params = new URLSearchParams();
  params.set("limit", String(options.limit ?? 12));
  if (options.start) params.set("start", options.start);
  if (options.end) params.set("end", options.end);
  if (options.interval) params.set("interval", options.interval);
  const res = await fetch(
    `${base}/countries/${iso3}/timeseries?${params.toString()}`,
    { cache: "no-store" },
  );

  if (!res.ok) {
    return [];
  }

  return res.json();
}

async function getCountryNews(iso3: string, limit = 8): Promise<NewsItem[]> {
  const base = apiBase();
  const res = await fetch(`${base}/countries/${iso3}/news?limit=${limit}`, {
    cache: "no-store",
  });

  if (!res.ok) {
    return [];
  }

  return res.json();
}

function normalizeIso3(maybe: unknown): string | null {
  if (typeof maybe === "string" && maybe.trim()) {
    return maybe.trim().toUpperCase();
  }
  return null;
}

const numberFmt = new Intl.NumberFormat("en-US", { maximumFractionDigits: 1 });

function fmtNum(
  value: number | null | undefined,
  opts?: Intl.NumberFormatOptions,
) {
  if (typeof value !== "number" || Number.isNaN(value)) return "N/A";
  const fmt = opts ? new Intl.NumberFormat("en-US", opts) : numberFmt;
  return fmt.format(value);
}

function fmtUsd(value: number | null | undefined) {
  if (typeof value !== "number" || Number.isNaN(value)) return "N/A";
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  }).format(value);
}

function formatViolenceType(typeId?: number | null): string | null {
  if (typeId === 1) return "Type 1 (State-based)";
  if (typeId === 2) return "Type 2 (Non-state)";
  if (typeId === 3) return "Type 3 (One-sided)";
  if (typeof typeId === "number") return `Type ${typeId}`;
  return null;
}

function buildLinePath(values: number[], width: number, height: number) {
  if (values.length === 0) return "";
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max === min ? 1 : max - min;
  const padding = 10;
  const innerW = width - padding * 2;
  const innerH = height - padding * 2;
  return values
    .map((v, idx) => {
      const x = padding + (innerW * idx) / Math.max(1, values.length - 1);
      const y = padding + innerH - ((v - min) / span) * innerH;
      return `${idx === 0 ? "M" : "L"} ${x.toFixed(1)} ${y.toFixed(1)}`;
    })
    .join(" ");
}

type PageProps = {
  params: { iso3: string };
};

/**
 * Accept a loose props shape to tolerate Next.js runtime differences
 * without using `any`.
 */
type LoosePageProps = Partial<PageProps> & {
  params?: { iso3?: unknown } | Promise<{ iso3?: unknown }>;
};

export default async function CountryPage(props: LoosePageProps) {
  const maybeParams = props.params ?? props;
  const resolved = await Promise.resolve(maybeParams as { iso3?: unknown });

  const iso3 = normalizeIso3(resolved?.iso3);

  if (!iso3) {
    return (
      <main style={{ maxWidth: 960, margin: "0 auto", padding: 24 }}>
        <Link href="/">← Back</Link>
        <h1>Invalid country code</h1>
        <p>Missing route parameter: iso3</p>
      </main>
    );
  }

  const c = await getCountry(iso3);
  const series = await getCountryTimeseries(iso3, {
    limit: 12,
    start: "2025-01-01",
    end: "2025-09-30",
    interval: "month",
  });
  const news = await getCountryNews(iso3, 8);

  if (!c) {
    return (
      <main style={{ maxWidth: 960, margin: "0 auto", padding: 24 }}>
        <Link href="/">← Back</Link>
        <h1>{iso3}</h1>
        <p>Detail data is not available yet.</p>
      </main>
    );
  }

  // Current API fields (defensive access)
  const risk = typeof c.score?.total === "number" ? c.score.total : null;
  const base = typeof c.score?.base === "number" ? c.score.base : null;
  const event = typeof c.score?.event === "number" ? c.score.event : null;
  const conf = typeof c.confidence === "number" ? c.confidence : null;
  const indicators = c.indicators ?? {};
  const eventSummary = c.event_summary ?? {};
  const cyberSummary = c.cyber_summary ?? {};
  const typeCounts = eventSummary.type_counts ?? {};
  const cyberGroups = Array.isArray(cyberSummary.groups)
    ? cyberSummary.groups.filter((g) => typeof g === "string" && g.trim())
    : [];
  const cyberGroupLabel = cyberGroups.length
    ? `Top groups: ${cyberGroups.join(", ")}`
    : "No group attribution yet.";
  const latestDataLabel = (() => {
    const gdpYear = indicators.gdp_year;
    const popYear = indicators.population_year;
    if (gdpYear || popYear) {
      if (gdpYear && popYear && gdpYear === popYear) {
        return `Latest data: ${gdpYear}`;
      }
      const parts = [gdpYear, popYear].filter(Boolean).join(" / ");
      return `Latest data: ${parts}`;
    }
    return "Latest data year not available";
  })();

  const seriesPoints = series.filter(
    (p) => typeof p.total === "number" && !Number.isNaN(p.total),
  );
  const seriesValues = seriesPoints.map((p) => p.total as number);
  const chartWidth = 640;
  const chartHeight = 180;
  const chartPadding = 10;
  const seriesMin = seriesValues.length ? Math.min(...seriesValues) : 0;
  const seriesMax = seriesValues.length ? Math.max(...seriesValues) : 0;
  const seriesSpan = seriesMax === seriesMin ? 1 : seriesMax - seriesMin;
  const seriesFlat = seriesValues.length > 0 && seriesMin === seriesMax;
  const seriesMidY = chartPadding + (chartHeight - chartPadding * 2) * 0.5;
  const seriesY = (value: number) => {
    if (seriesFlat) return seriesMidY;
    return (
      chartPadding +
      (chartHeight - chartPadding * 2) -
      ((value - seriesMin) / seriesSpan) * (chartHeight - chartPadding * 2)
    );
  };
  const seriesX = (idx: number) => {
    if (seriesValues.length <= 1) {
      return chartWidth * 0.5;
    }
    return (
      chartPadding +
      ((chartWidth - chartPadding * 2) * idx) /
        Math.max(1, seriesValues.length - 1)
    );
  };
  const linePoints =
    seriesValues.length === 1
      ? `${chartPadding},${seriesY(seriesValues[0]).toFixed(1)} ${(
          chartWidth - chartPadding
        ).toFixed(1)},${seriesY(seriesValues[0]).toFixed(1)}`
      : seriesValues
          .map((v, idx) => {
            const x = seriesX(idx);
            const y = seriesY(v);
            return `${x.toFixed(1)},${y.toFixed(1)}`;
          })
          .join(" ");
  const startLabel = seriesPoints[0]?.as_of ?? "";
  const endLabel = seriesPoints[seriesPoints.length - 1]?.as_of ?? "";

  return (
    <main className={styles.page}>
      <div className={styles.shell}>
        <Link href="/" className={styles.back}>
          ← Back
        </Link>

        <section className={styles.hero}>
          <div className={styles.heroTitle}>
            <h1 className={styles.title}>
              {c.name} ({c.iso3})
            </h1>
            <div className={styles.scoreBadge}>
              {risk !== null ? risk.toFixed(1) : "N/A"}
            </div>
          </div>

          <div className={styles.heroMeta}>
            <span className={`${styles.pill} ${styles.pillAccent}`}>
              Confidence {conf !== null ? `${Math.round(conf * 100)}%` : "N/A"}
            </span>
            <span className={styles.pill}>
              Base {base !== null ? base.toFixed(1) : "N/A"}
            </span>
            <span className={styles.pill}>
              Event {event !== null ? event.toFixed(1) : "N/A"}
            </span>
          </div>
        </section>

        <section className={styles.grid}>
          <div className={styles.card}>
            <div className={styles.cardTitle}>Economic indicators</div>
            <div className={styles.metricList}>
              <div className={styles.metricRow}>
                <span className={styles.metricLabel}>GDP per capita</span>
                <span className={styles.metricValue}>
                  {fmtUsd(indicators.gdp_per_capita)}
                </span>
              </div>
              <div className={styles.metricRow}>
                <span className={styles.metricLabel}>GDP (current USD)</span>
                <span className={styles.metricValue}>
                  {fmtUsd(indicators.gdp_current_usd)}
                </span>
              </div>
              <div className={styles.metricRow}>
                <span className={styles.metricLabel}>Population</span>
                <span className={styles.metricValue}>
                  {fmtNum(indicators.population, { maximumFractionDigits: 0 })}
                </span>
              </div>
            </div>
            <div className={styles.footnote}>{latestDataLabel}</div>
          </div>

          <div className={styles.card}>
            <div className={styles.cardTitle}>Conflict events (UCDP)</div>
            <div className={styles.metricList}>
              <div className={styles.metricRow}>
                <span className={styles.metricLabel}>Events</span>
                <span className={styles.metricValue}>
                  {fmtNum(eventSummary.count, { maximumFractionDigits: 0 })}
                </span>
              </div>
              <div className={styles.metricRow}>
                <span className={styles.metricLabel}>
                  Fatalities ({eventSummary.fatality_mode ?? "best"})
                </span>
                <span className={styles.metricValue}>
                  {fmtNum(eventSummary.fatalities, {
                    maximumFractionDigits: 0,
                  })}
                </span>
              </div>
            </div>
            <div className={styles.typeRow}>
              <span className={styles.typePill}>
                Type 1 (State-based): {typeCounts["1"] ?? 0}
              </span>
              <span className={styles.typePill}>
                Type 2 (Non-state): {typeCounts["2"] ?? 0}
              </span>
              <span className={styles.typePill}>
                Type 3 (One-sided): {typeCounts["3"] ?? 0}
              </span>
            </div>
          </div>

          <div className={`${styles.card} ${styles.cardWide}`}>
            <div className={styles.cardTitle}>
              Cyber activity (MITRE ATT&amp;CK)
            </div>
            <div className={styles.metricList}>
              <div className={styles.metricRow}>
                <span className={styles.metricLabel}>APT groups</span>
                <span className={styles.metricValue}>
                  {fmtNum(cyberSummary.count, { maximumFractionDigits: 0 })}
                </span>
              </div>
            </div>
            <div className={styles.footnote}>{cyberGroupLabel}</div>
          </div>

          <div className={`${styles.card} ${styles.cardWide}`}>
            <div className={styles.cardTitle}>Time series</div>
            <div className={styles.chartWrap}>
              {seriesPoints.length ? (
                <div className={styles.chartFrame}>
                  {seriesFlat ? (
                    <div className={styles.axisSingle}>
                      <span className={styles.axisLabel}>Risk score</span>
                      <span className={styles.axisValue}>
                        {fmtNum(seriesMax, { maximumFractionDigits: 1 })}
                      </span>
                    </div>
                  ) : (
                    <div className={styles.chartAxis}>
                      <span className={styles.axisValue}>
                        {fmtNum(seriesMax, { maximumFractionDigits: 1 })}
                      </span>
                      <span className={styles.axisLabel}>Risk score</span>
                      <span className={styles.axisValue}>
                        {fmtNum(seriesMin, { maximumFractionDigits: 1 })}
                      </span>
                    </div>
                  )}
                  <svg
                    width="100%"
                    height="180"
                    viewBox={`0 0 ${chartWidth} ${chartHeight}`}
                  >
                    {seriesFlat ? (
                      <line
                        x1={chartPadding}
                        y1={seriesMidY}
                        x2={chartWidth - chartPadding}
                        y2={seriesMidY}
                        stroke="#fbbf24"
                        strokeWidth="4"
                        strokeLinecap="round"
                        opacity="0.9"
                      />
                    ) : (
                      <polyline
                        points={linePoints}
                        fill="none"
                        stroke="#fbbf24"
                        strokeWidth="4"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        opacity="0.9"
                      />
                    )}
                    {seriesValues.map((v, idx) => {
                      const x = seriesX(idx);
                      const y = seriesY(v);
                      return (
                        <circle key={idx} cx={x} cy={y} r="4" fill="#f8fafc" />
                      );
                    })}
                  </svg>
                </div>
              ) : (
                <div className={styles.placeholder}>
                  Not enough history yet.
                </div>
              )}
              <div className={styles.chartLabel}>
                <span>{startLabel || "N/A"}</span>
                <span>{endLabel || "N/A"}</span>
              </div>
            </div>
          </div>

          <div className={`${styles.card} ${styles.cardWide}`}>
            <div className={styles.cardTitle}>Recent reports</div>
            <div className={`${styles.newsList} ${styles.newsScroll}`}>
              {news.length ? (
                news.map((item, idx) => (
                  <div key={`${item.date}-${idx}`} className={styles.newsItem}>
                    <div className={styles.newsDate}>{item.date || "N/A"}</div>
                    <div className={styles.newsHeadline}>{item.headline}</div>
                    <div className={styles.newsMeta}>
                      {item.source ? item.source : "UCDP"}
                      {formatViolenceType(item.type_of_violence)
                        ? ` · ${formatViolenceType(item.type_of_violence)}`
                        : ""}
                    </div>
                  </div>
                ))
              ) : (
                <div className={styles.placeholder}>
                  No recent reports for this country.
                </div>
              )}
            </div>
          </div>
        </section>
      </div>
    </main>
  );
}
