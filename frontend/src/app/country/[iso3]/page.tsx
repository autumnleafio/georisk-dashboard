import Link from "next/link";

import styles from "./country.module.css";

/**
 * Country detail shape returned by the current API.
 * NOTE:
 * - The API does NOT return `latest.*` yet.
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

async function getCountryNews(iso3: string, limit = 0): Promise<NewsItem[]> {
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
  const news = await getCountryNews(iso3);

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
  const ucdpWindowLabel = "2025-01-01 to 2025-09-30";
  const hasEventWindow =
    typeof eventSummary.count === "number" &&
    !Number.isNaN(eventSummary.count);
  const cyberGroups = Array.isArray(cyberSummary.groups)
    ? cyberSummary.groups.filter((g) => typeof g === "string" && g.trim())
    : [];
  const sortedNews = [...news].sort((a, b) =>
    (b.date ?? "").localeCompare(a.date ?? ""),
  );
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
            <div className={styles.cardTitle}>
              Jan-Sep totals (UCDP events / fatalities / types)
            </div>
            {hasEventWindow ? (
              <>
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
                <div className={styles.footnote}>
                  Window: {ucdpWindowLabel}
                </div>
              </>
            ) : (
              <div className={styles.placeholder}>
                No UCDP events in the selected window.
              </div>
            )}
          </div>

          <div className={`${styles.card} ${styles.cardWide}`}>
            <div className={styles.cardTitle}>Recent reports</div>
            <div className={`${styles.newsList} ${styles.newsScroll}`}>
              {sortedNews.length ? (
                sortedNews.map((item, idx) => (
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
