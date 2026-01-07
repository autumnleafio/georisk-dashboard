"use client";

import { useMemo, useState } from "react";
import DashboardKpi from "@/components/DashboardKpi";
import WorldMapLeaflet from "@/components/WorldMapLeaflet";
import Link from "next/link";
import TopRiskPanel from "@/components/TopRiskPanel";

export type CountrySummary = {
  iso3: string;
  name: string;
  risk_score: number;
  confidence: number;
};

type FilterKey = "all" | "high" | "medium" | "low";

type Props = {
  countries: CountrySummary[];
};

/**
 * Return true if a country matches the active risk filter.
 */
function matchesFilter(c: CountrySummary, f: FilterKey): boolean {
  if (f === "all") return true;
  if (f === "high") return c.risk_score >= 70;
  if (f === "medium") return c.risk_score >= 40 && c.risk_score < 70;
  return c.risk_score < 40;
}

/**
 * Human-readable label for the current filter.
 */
function labelForFilter(f: FilterKey): string {
  if (f === "high") return "High risk (≥ 70)";
  if (f === "medium") return "Medium risk (40–69.9)";
  if (f === "low") return "Low risk (< 40)";
  return "All countries";
}

export default function DashboardClient({ countries }: Props) {
  const [filter, setFilter] = useState<FilterKey>("all");

  // Apply filter on the client side.
  const filtered = useMemo(
    () => countries.filter((c) => matchesFilter(c, filter)),
    [countries, filter],
  );

  return (
    <>
      {/* KPI cards drive the filter state */}
      <DashboardKpi
        countries={countries}
        activeFilter={filter}
        onFilterChange={setFilter}
      />

      {/* Filter indicator + reset */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          margin: "6px 0 10px",
        }}
      >
        <div style={{ fontSize: 13, color: "CanvasText" }}>
          Showing: <b>{labelForFilter(filter)}</b> — {filtered.length} countries
        </div>

        {filter !== "all" && (
          <button
            type="button"
            onClick={() => setFilter("all")}
            style={{
              border: "1px solid rgba(127,127,127,0.35)",
              background: "Canvas",
              color: "CanvasText",
              borderRadius: 999,
              padding: "6px 10px",
              cursor: "pointer",
              fontSize: 12,
              lineHeight: 1.2,
            }}
          >
            Clear filter
          </button>
        )}
      </div>

      {/* Large world map reflects the active filter (High / Medium / Low / All) */}
      <section
        style={{
          margin: "10px 0 18px",
          display: "grid",
          gridTemplateColumns: "minmax(0, 1fr) 340px",
          gap: 12,
          alignItems: "start",
        }}
      >
        <div style={{ minWidth: 0 }}>
          <WorldMapLeaflet countries={filtered} heightPx={560} />
        </div>

        <div>
          <TopRiskPanel countries={countries} topN={8} />
        </div>
      </section>

      {/* Table uses the same filtered list */}
      <table
        style={{ width: "100%", borderCollapse: "collapse", marginTop: 12 }}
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
