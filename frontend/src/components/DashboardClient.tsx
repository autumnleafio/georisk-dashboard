"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import DashboardKpi from "@/components/DashboardKpi";
import TopRiskPanel from "@/components/TopRiskPanel";
import WorldMapLeaflet from "@/components/WorldMapLeaflet";
import Link from "next/link";

export type CountrySummary = {
  iso3: string;
  name: string;
  risk_score: number;
  confidence: number;
  cyber_score?: number;
  cyber_coverage?: boolean;
};

type NewsItem = {
  iso3: string;
  country: string;
  date: string;
  headline: string;
  source?: string;
  type_of_violence?: number | null;
};

type RiskFilter = "high" | "medium" | "low";

type Meta = {
  dataset_version: string;
  as_of: string;
  last_updated_utc: string;
  coverage: { start: string; end: string };
  notes: string[];
};

type Props = {
  initialCountries: CountrySummary[];
  initialNews: NewsItem[];
  initialAsOf: string;
};

const ALL_FILTERS: RiskFilter[] = ["low", "medium", "high"];

function riskTier(score: number): RiskFilter {
  if (score >= 70) return "high";
  if (score >= 40) return "medium";
  return "low";
}

function matchesFilter(c: CountrySummary, filters: RiskFilter[]): boolean {
  if (filters.length === ALL_FILTERS.length) return true;
  return filters.includes(riskTier(c.risk_score));
}

function labelForFilters(filters: RiskFilter[]): string {
  if (filters.length === ALL_FILTERS.length) return "All countries";
  const labels: Record<RiskFilter, string> = {
    high: "High risk (≥ 70)",
    medium: "Medium risk (40–69.9)",
    low: "Low risk (< 40)",
  };
  const order: RiskFilter[] = ["high", "medium", "low"];
  return order
    .filter((f) => filters.includes(f))
    .map((f) => labels[f])
    .join(" + ");
}

function formatViolenceType(typeId?: number | null): string | null {
  if (typeId === 1) return "Type 1 (State-based)";
  if (typeId === 2) return "Type 2 (Non-state)";
  if (typeId === 3) return "Type 3 (One-sided)";
  if (typeof typeId === "number") return `Type ${typeId}`;
  return null;
}

function monthKey(value?: string | null): string | null {
  if (!value || typeof value !== "string") return null;
  const match = value.match(/^(\d{4}-\d{2})/);
  return match ? match[1] : null;
}

function monthFromDate(value?: string | null): string {
  return monthKey(value) ?? "";
}

function endOfMonthFromMonth(value: string): string | null {
  const match = value.match(/^(\d{4})-(\d{2})$/);
  if (!match) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  if (!Number.isInteger(year) || !Number.isInteger(month)) return null;
  if (month < 1 || month > 12) return null;
  const lastDay = new Date(Date.UTC(year, month, 0));
  return lastDay.toISOString().slice(0, 10);
}

function publicApiBase(): string {
  // Browser fetch should use NEXT_PUBLIC_API_BASE.
  return process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";
}

async function fetchMeta(asOf?: string): Promise<Meta> {
  const base = publicApiBase();
  const url = asOf
    ? `${base}/meta?as_of=${encodeURIComponent(asOf)}`
    : `${base}/meta`;

  const res = await fetch(url, { cache: "no-store" });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`Failed to fetch meta: ${res.status} ${text}`);
  }
  return res.json();
}

async function fetchCountries(asOf?: string): Promise<CountrySummary[]> {
  const base = publicApiBase();
  const url = asOf
    ? `${base}/countries?as_of=${encodeURIComponent(asOf)}`
    : `${base}/countries`;

  const res = await fetch(url, { cache: "no-store" });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`Failed to fetch countries: ${res.status} ${text}`);
  }
  return res.json();
}

async function fetchNews(asOf?: string): Promise<NewsItem[]> {
  const base = publicApiBase();
  const url = asOf
    ? `${base}/news?as_of=${encodeURIComponent(asOf)}`
    : `${base}/news`;
  const res = await fetch(url, { cache: "no-store" });
  if (!res.ok) {
    return [];
  }
  return res.json();
}

/**
 * Convert API errors into a user-friendly message.
 * We intentionally hide raw JSON/stack traces in the UI.
 */
function friendlyError(message: string, asOf: string | null): string {
  // Example: Failed to fetch meta: 404 {"detail":"Snapshot not found: 2026-01-07"}
  if (message.includes("Snapshot not found") && asOf) {
    const label = monthKey(asOf) ?? asOf;
    return `No snapshot for ${label}. Try another month or click “Latest”.`;
  }
  if (message.includes("404")) {
    return "Data not found for the selected snapshot.";
  }
  return "Failed to fetch data. Please try again.";
}

export default function DashboardClient({
  initialCountries,
  initialNews,
  initialAsOf,
}: Props) {
  const [filters, setFilters] = useState<RiskFilter[]>(ALL_FILTERS);

  // "activeAsOf" is the applied snapshot date.
  // - null means "latest" (no as_of query parameter).
  const [activeAsOf, setActiveAsOf] = useState<string | null>(initialAsOf);

  // Input state is independent from the applied snapshot.
  const [inputMonth, setInputMonth] = useState<string>(
    monthFromDate(initialAsOf),
  );

  // Data currently displayed.
  const [countries, setCountries] =
    useState<CountrySummary[]>(initialCountries);
  const [news, setNews] = useState<NewsItem[]>(initialNews);
  const [meta, setMeta] = useState<Meta | null>(null);

  // Loading & error for the apply action.
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string>("");

  useEffect(() => {
    setCountries(initialCountries);
    setNews(initialNews);
    setActiveAsOf(initialAsOf);
    setInputMonth(monthFromDate(initialAsOf));
    setMeta(null);
    setError("");
    setLoading(false);
    setFilters(ALL_FILTERS);
  }, [initialCountries, initialNews, initialAsOf]);

  const filtered = useMemo(
    () => countries.filter((c) => matchesFilter(c, filters)),
    [countries, filters],
  );

  const toggleFilter = useCallback((f: RiskFilter) => {
    setFilters((prev) => {
      const next = new Set(prev);
      if (next.has(f)) {
        next.delete(f);
      } else {
        next.add(f);
      }
      if (next.size === 0) {
        return prev;
      }
      return Array.from(next);
    });
  }, []);

  const selectAllFilters = useCallback(() => {
    setFilters(ALL_FILTERS);
  }, []);

  /**
   * Apply the selected snapshot date.
   * This fetches data first; only on success do we update the active snapshot.
   */
  const applyAsOf = useCallback(async (nextAsOf: string | null) => {
    setLoading(true);
    setError("");

    try {
      const [m, c, n] = await Promise.all([
        fetchMeta(nextAsOf ?? undefined),
        fetchCountries(nextAsOf ?? undefined),
        fetchNews(nextAsOf ?? undefined),
      ]);

      // Update displayed data.
      setMeta(m);
      setCountries(c);
      setNews(n);

      // Commit the selection.
      setActiveAsOf(nextAsOf);

      // Optional: reset risk filter when the dataset changes.
      setFilters(ALL_FILTERS);
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Unknown error";
      setError(friendlyError(msg, nextAsOf));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const handler = () => {
      setInputMonth(monthFromDate(initialAsOf));
      void applyAsOf(null);
    };
    window.addEventListener("georisk:refresh", handler);
    return () => {
      window.removeEventListener("georisk:refresh", handler);
    };
  }, [applyAsOf, initialAsOf]);

  // Display label for "latest" mode.
  const activeLabel = activeAsOf
    ? (monthKey(activeAsOf) ?? activeAsOf)
    : "Latest";
  const activeMonth = useMemo(() => {
    const direct = monthKey(activeAsOf);
    if (direct) return direct;
    const months = news
      .map((item) => monthKey(item.date))
      .filter((item): item is string => Boolean(item))
      .sort();
    return months.length ? months[months.length - 1] : null;
  }, [activeAsOf, news]);
  const visibleNews = useMemo(() => {
    const scoped = activeMonth
      ? news.filter((item) => monthKey(item.date) === activeMonth)
      : news;
    return [...scoped].sort((a, b) =>
      (b.date ?? "").localeCompare(a.date ?? ""),
    );
  }, [activeMonth, news]);

  return (
    <>
      <section
        style={{
          margin: "12px 0 14px",
          padding: "12px 14px",
          borderRadius: 14,
          border: "1px solid rgba(255,255,255,0.12)",
          background: "rgba(15, 23, 42, 0.5)",
          color: "inherit",
          fontSize: 12,
          lineHeight: 1.5,
        }}
      >
        <div style={{ fontWeight: 700, letterSpacing: "0.06em" }}>
          Data sources & constraints
        </div>
        <div style={{ opacity: 0.9, marginTop: 6 }}>
          Sources: World Bank (macro indicators), UCDP GED Candidate 25.01.25.09
          (conflict events), MITRE ATT&amp;CK (APT groups). Scoring: total = 0.4
          × base + 0.45 × event + 0.15 × cyber; UCDP window is fixed to
          2025-01-01 through 2025-09-30. Constraints: UCDP is paged and
          rate-limited, but the pipeline attempts full coverage within the
          window (no max_pages cap). MITRE country attribution is heuristic;
          cyber scores are proxy counts, not incident totals.
        </div>
      </section>

      {/* As-of control row */}
      <section
        style={{
          display: "flex",
          gap: 10,
          alignItems: "center",
          flexWrap: "wrap",
          padding: "10px 12px",
          border: "1px solid rgba(255,255,255,0.10)",
          borderRadius: 14,
          background: "rgba(255,255,255,0.06)",
          color: "inherit",
          margin: "12px 0 12px",
        }}
      >
        <div style={{ fontSize: 13, opacity: 0.9 }}>
          As-of: <b>{activeLabel}</b>
          {meta?.last_updated_utc ? (
            <span style={{ opacity: 0.75 }}>
              {" "}
              ・ Updated: {meta.last_updated_utc}
            </span>
          ) : null}
        </div>

        <div
          style={{
            display: "flex",
            gap: 8,
            alignItems: "center",
            marginLeft: "auto",
          }}
        >
          <input
            type="month"
            value={inputMonth}
            onChange={(e) => setInputMonth(e.target.value)}
            style={{
              border: "1px solid rgba(255,255,255,0.18)",
              borderRadius: 10,
              padding: "6px 10px",
              fontSize: 13,
              background: "rgba(0,0,0,0.15)",
              color: "inherit",
            }}
            aria-label="Select snapshot month"
          />

          <button
            type="button"
            onClick={() => {
              const asOf = inputMonth ? endOfMonthFromMonth(inputMonth) : null;
              if (asOf) {
                void applyAsOf(asOf);
              }
            }}
            disabled={loading || !inputMonth}
            style={{
              border: "1px solid rgba(255,255,255,0.18)",
              background: "rgba(255,255,255,0.10)",
              color: "inherit",
              borderRadius: 999,
              padding: "6px 12px",
              cursor: loading ? "not-allowed" : "pointer",
              fontSize: 13,
              fontWeight: 700,
            }}
          >
            Apply
          </button>

          <button
            type="button"
            onClick={() => {
              // Switch to "latest" mode (no as_of query param).
              // Keep the input at initialAsOf for convenience.
              setInputMonth(monthFromDate(initialAsOf));
              void applyAsOf(null);
            }}
            disabled={loading}
            style={{
              border: "1px solid rgba(255,255,255,0.18)",
              background: "rgba(255,255,255,0.10)",
              color: "inherit",
              borderRadius: 999,
              padding: "6px 12px",
              cursor: loading ? "not-allowed" : "pointer",
              fontSize: 13,
              fontWeight: 600,
            }}
          >
            Latest
          </button>
        </div>

        {loading && (
          <span style={{ fontSize: 12, opacity: 0.75 }}>Loading…</span>
        )}
        {error && (
          <span
            style={{
              fontSize: 12,
              padding: "4px 8px",
              borderRadius: 999,
              border: "1px solid rgba(239,68,68,0.35)",
              background: "rgba(239,68,68,0.12)",
              color: "inherit",
            }}
          >
            {error}
          </span>
        )}
      </section>

      {/* KPI cards drive the risk filter */}
      <DashboardKpi
        countries={countries}
        activeFilters={filters}
        onToggleFilter={toggleFilter}
        onSelectAll={selectAllFilters}
      />

      {/* Filter indicator */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          margin: "6px 0 10px",
          color: "inherit",
        }}
      >
        <div style={{ fontSize: 13, opacity: 0.9 }}>
          Showing: <b>{labelForFilters(filters)}</b> — {filtered.length}{" "}
          countries
        </div>

        {filters.length !== ALL_FILTERS.length && (
          <button
            type="button"
            onClick={selectAllFilters}
            style={{
              border: "1px solid rgba(255,255,255,0.18)",
              background: "rgba(255,255,255,0.10)",
              color: "inherit",
              borderRadius: 999,
              padding: "6px 10px",
              cursor: "pointer",
              fontSize: 12,
              fontWeight: 600,
            }}
          >
            Reset filters
          </button>
        )}
      </div>

      {/* Map + Top risks row */}
      <section
        style={{
          display: "flex",
          gap: 16,
          alignItems: "stretch",
          margin: "10px 0 18px",
          flexWrap: "wrap",
        }}
      >
        <div style={{ flex: "1 1 720px", minWidth: 0 }}>
          <WorldMapLeaflet countries={filtered} heightPx={560} />
        </div>
        <div style={{ flex: "0 1 320px", minWidth: 260 }}>
          <TopRiskPanel countries={countries} topN={8} heightPx={560} />
        </div>
      </section>

      <section
        style={{
          marginTop: 12,
          padding: "18px 18px",
          borderRadius: 18,
          border: "1px solid rgba(255,255,255,0.12)",
          background: "rgba(15, 23, 42, 0.55)",
          backdropFilter: "blur(14px)",
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 12,
            marginBottom: 12,
          }}
        >
          <h2 style={{ margin: 0, fontSize: 16, letterSpacing: "0.08em" }}>
            Conflict reports (selected month)
          </h2>
          <span style={{ fontSize: 12, opacity: 0.7 }}>
            {visibleNews.length
              ? `${visibleNews.length} items${
                  activeMonth ? ` · ${activeMonth}` : ""
                }`
              : "No news yet"}
          </span>
        </div>

        <div
          style={{
            display: "grid",
            gap: 10,
            maxHeight: 360,
            overflowY: "auto",
            paddingRight: 4,
          }}
        >
          {visibleNews.length ? (
            visibleNews.map((item, idx) => (
              <div
                key={`${item.iso3}-${item.date}-${idx}`}
                style={{
                  display: "grid",
                  gridTemplateColumns:
                    "minmax(90px, 120px) minmax(0, 1fr) auto",
                  gap: 12,
                  alignItems: "center",
                  padding: "10px 12px",
                  borderRadius: 12,
                  background: "rgba(255,255,255,0.08)",
                }}
              >
                <div
                  style={{
                    fontSize: 12,
                    opacity: 0.75,
                    fontVariantNumeric: "tabular-nums",
                  }}
                >
                  {item.date || "N/A"}
                </div>
                <div style={{ display: "grid", gap: 4 }}>
                  <div
                    style={{
                      fontWeight: 600,
                      lineHeight: 1.4,
                      wordBreak: "break-word",
                    }}
                  >
                    {item.headline}
                  </div>
                  <div style={{ fontSize: 12, opacity: 0.7 }}>
                    {item.country} ({item.iso3})
                    {item.source ? ` · ${item.source}` : ""}
                    {formatViolenceType(item.type_of_violence)
                      ? ` · ${formatViolenceType(item.type_of_violence)}`
                      : ""}
                  </div>
                </div>
                <Link
                  href={`/country/${item.iso3}`}
                  style={{
                    fontSize: 12,
                    fontWeight: 600,
                    color: "#f8fafc",
                    padding: "6px 10px",
                    borderRadius: 999,
                    border: "1px solid rgba(255,255,255,0.2)",
                    textDecoration: "none",
                  }}
                >
                  See country
                </Link>
              </div>
            ))
          ) : (
            <div style={{ opacity: 0.7, fontSize: 13 }}>
              News will appear after the next UCDP refresh.
            </div>
          )}
        </div>
      </section>
    </>
  );
}
