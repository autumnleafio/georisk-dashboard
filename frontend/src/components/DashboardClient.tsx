"use client";

import { useMemo, useState } from "react";
import DashboardKpi from "@/components/DashboardKpi";
import TopRiskPanel from "@/components/TopRiskPanel";
import WorldMapLeaflet from "@/components/WorldMapLeaflet";
import Link from "next/link";

export type CountrySummary = {
  iso3: string;
  name: string;
  risk_score: number;
  confidence: number;
};

type FilterKey = "all" | "high" | "medium" | "low";

type Meta = {
  dataset_version: string;
  as_of: string;
  last_updated_utc: string;
  coverage: { start: string; end: string };
  notes: string[];
};

type Props = {
  initialCountries: CountrySummary[];
  initialAsOf: string;
};

function matchesFilter(c: CountrySummary, f: FilterKey): boolean {
  if (f === "all") return true;
  if (f === "high") return c.risk_score >= 70;
  if (f === "medium") return c.risk_score >= 40 && c.risk_score < 70;
  return c.risk_score < 40;
}

function labelForFilter(f: FilterKey): string {
  if (f === "high") return "High risk (≥ 70)";
  if (f === "medium") return "Medium risk (40–69.9)";
  if (f === "low") return "Low risk (< 40)";
  return "All countries";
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

/**
 * Convert API errors into a user-friendly message.
 * We intentionally hide raw JSON/stack traces in the UI.
 */
function friendlyError(message: string, asOf: string | null): string {
  // Example: Failed to fetch meta: 404 {"detail":"Snapshot not found: 2026-01-07"}
  if (message.includes("Snapshot not found") && asOf) {
    return `No snapshot for ${asOf}. Try another date or click “Latest”.`;
  }
  if (message.includes("404")) {
    return "Data not found for the selected snapshot.";
  }
  return "Failed to fetch data. Please try again.";
}

export default function DashboardClient({
  initialCountries,
  initialAsOf,
}: Props) {
  const [filter, setFilter] = useState<FilterKey>("all");

  // "activeAsOf" is the applied snapshot date.
  // - null means "latest" (no as_of query parameter).
  const [activeAsOf, setActiveAsOf] = useState<string | null>(initialAsOf);

  // Input state is independent from the applied snapshot.
  const [inputAsOf, setInputAsOf] = useState<string>(initialAsOf);

  // Data currently displayed.
  const [countries, setCountries] =
    useState<CountrySummary[]>(initialCountries);
  const [meta, setMeta] = useState<Meta | null>(null);

  // Loading & error for the apply action.
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string>("");

  const filtered = useMemo(
    () => countries.filter((c) => matchesFilter(c, filter)),
    [countries, filter],
  );

  /**
   * Apply the selected snapshot date.
   * This fetches data first; only on success do we update the active snapshot.
   */
  async function applyAsOf(nextAsOf: string | null) {
    setLoading(true);
    setError("");

    try {
      const [m, c] = await Promise.all([
        fetchMeta(nextAsOf ?? undefined),
        fetchCountries(nextAsOf ?? undefined),
      ]);

      // Update displayed data.
      setMeta(m);
      setCountries(c);

      // Commit the selection.
      setActiveAsOf(nextAsOf);

      // Optional: reset risk filter when the dataset changes.
      setFilter("all");
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Unknown error";
      setError(friendlyError(msg, nextAsOf));
    } finally {
      setLoading(false);
    }
  }

  // Display label for "latest" mode.
  const activeLabel = activeAsOf ?? "Latest";

  return (
    <>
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
            type="date"
            value={inputAsOf}
            onChange={(e) => setInputAsOf(e.target.value)}
            style={{
              border: "1px solid rgba(255,255,255,0.18)",
              borderRadius: 10,
              padding: "6px 10px",
              fontSize: 13,
              background: "rgba(0,0,0,0.15)",
              color: "inherit",
            }}
            aria-label="Select snapshot date"
          />

          <button
            type="button"
            onClick={() => applyAsOf(inputAsOf)}
            disabled={loading || !inputAsOf}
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
              setInputAsOf(initialAsOf);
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

          <a
            href="/api/logout"
            style={{
              border: "1px solid rgba(255,255,255,0.18)",
              background: "transparent",
              color: "inherit",
              borderRadius: 999,
              padding: "6px 12px",
              textDecoration: "none",
              fontSize: 13,
              fontWeight: 600,
            }}
          >
            Logout
          </a>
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
        activeFilter={filter}
        onFilterChange={setFilter}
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
          Showing: <b>{labelForFilter(filter)}</b> — {filtered.length} countries
        </div>

        {filter !== "all" && (
          <button
            type="button"
            onClick={() => setFilter("all")}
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
            Clear filter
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
          <TopRiskPanel countries={countries} topN={8} />
        </div>
      </section>

      {/* Table uses filtered list */}
      <table
        style={{
          width: "100%",
          borderCollapse: "collapse",
          marginTop: 12,
          color: "inherit",
        }}
      >
        <thead>
          <tr>
            <th style={{ textAlign: "left" }}>Country</th>
            <th style={{ textAlign: "left" }}>ISO3</th>
            <th style={{ textAlign: "right" }}>Risk</th>
            <th style={{ textAlign: "right" }}>Conf.</th>
          </tr>
        </thead>
        <tbody>
          {filtered.map((c) => (
            <tr key={c.iso3}>
              <td>
                <Link href={`/country/${c.iso3}`}>{c.name}</Link>
              </td>
              <td>{c.iso3}</td>
              <td style={{ textAlign: "right" }}>{c.risk_score.toFixed(1)}</td>
              <td style={{ textAlign: "right" }}>
                {Math.round(c.confidence * 100)}%
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
