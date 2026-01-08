import type React from "react";

type CountrySummary = {
  iso3: string;
  name: string;
  risk_score: number;
  confidence: number;
};

type FilterKey = "all" | "high" | "medium" | "low";

type Props = {
  countries: CountrySummary[];
  activeFilter?: FilterKey;
  onFilterChange?: (f: FilterKey) => void;
};

/**
 * Format a number with a fixed number of decimals, but avoid "-0.0" etc.
 */
function formatNumber(n: number, digits: number): string {
  const v = Number.isFinite(n) ? n : 0;
  const s = v.toFixed(digits);
  return s === "-0.0" ? "0.0" : s;
}

/**
 * KPI cards should remain readable regardless of global CSS.
 * We explicitly set text colors to avoid "white-on-white" issues.
 */
function cardStyle(active: boolean): React.CSSProperties {
  return {
    border: "1px solid #e5e7eb",
    borderRadius: 16,
    padding: 14,
    background: active ? "#f3f4f6" : "#ffffff",
    color: "#111827",
    cursor: "pointer",
    userSelect: "none",
  };
}

/**
 * Pill buttons need explicit background + text color to prevent unreadable styles.
 */
function pillStyle(active: boolean): React.CSSProperties {
  return {
    border: "1px solid #e5e7eb",
    background: active ? "#111827" : "#ffffff",
    color: active ? "#ffffff" : "#111827",
    borderRadius: 999,
    padding: "6px 10px",
    cursor: "pointer",
    fontSize: 12,
    lineHeight: 1.2,
  };
}

export default function DashboardKpi({
  countries,
  activeFilter = "all",
  onFilterChange,
}: Props) {
  // Defensive: avoid divide-by-zero in early dev or empty datasets.
  const n = countries.length;

  const avgRisk =
    n === 0 ? 0 : countries.reduce((acc, c) => acc + c.risk_score, 0) / n;

  const avgConf =
    n === 0 ? 0 : countries.reduce((acc, c) => acc + c.confidence, 0) / n;

  const highRisk = countries.filter((c) => c.risk_score >= 70).length;
  const mediumRisk = countries.filter(
    (c) => c.risk_score >= 40 && c.risk_score < 70,
  ).length;
  const lowRisk = countries.filter((c) => c.risk_score < 40).length;

  return (
    <section style={{ margin: "14px 0 18px" }}>
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(4, minmax(0, 1fr))",
          gap: 12,
        }}
      >
        <div
          role="button"
          tabIndex={0}
          onClick={() => onFilterChange?.("all")}
          onKeyDown={(e) =>
            e.key === "Enter" ? onFilterChange?.("all") : null
          }
          style={cardStyle(activeFilter === "all")}
          aria-label="Show all countries"
        >
          <div style={{ fontSize: 12, color: "#374151" }}>Countries</div>
          <div style={{ fontSize: 32, fontWeight: 800, lineHeight: 1.1 }}>
            {n}
          </div>
          <div style={{ fontSize: 12, color: "#374151", marginTop: 6 }}>
            Low {lowRisk} / Med {mediumRisk} / High {highRisk}
          </div>
        </div>

        <div
          style={{
            border: "1px solid #e5e7eb",
            borderRadius: 16,
            padding: 14,
            background: "#ffffff",
            color: "#111827",
          }}
        >
          <div style={{ fontSize: 12, color: "#374151" }}>Average Risk</div>
          <div style={{ fontSize: 32, fontWeight: 800, lineHeight: 1.1 }}>
            {formatNumber(avgRisk, 1)}
          </div>
          <div style={{ fontSize: 12, color: "#374151", marginTop: 6 }}>
            Scale: 0–100
          </div>
        </div>

        <div
          role="button"
          tabIndex={0}
          onClick={() => onFilterChange?.("high")}
          onKeyDown={(e) =>
            e.key === "Enter" ? onFilterChange?.("high") : null
          }
          style={cardStyle(activeFilter === "high")}
          aria-label="Show high risk countries"
        >
          <div style={{ fontSize: 12, color: "#374151" }}>High Risk</div>
          <div style={{ fontSize: 32, fontWeight: 800, lineHeight: 1.1 }}>
            {highRisk}
          </div>
          <div style={{ fontSize: 12, color: "#374151", marginTop: 6 }}>
            Threshold: ≥ 70
          </div>
        </div>

        <div
          style={{
            border: "1px solid #e5e7eb",
            borderRadius: 16,
            padding: 14,
            background: "#ffffff",
            color: "#111827",
          }}
        >
          <div style={{ fontSize: 12, color: "#374151" }}>Avg Confidence</div>
          <div style={{ fontSize: 32, fontWeight: 800, lineHeight: 1.1 }}>
            {Math.round(avgConf * 100)}%
          </div>
          <div style={{ fontSize: 12, color: "#374151", marginTop: 6 }}>
            Average reliability of source data
          </div>
        </div>
      </div>

      {/* Small filter shortcut row */}
      <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
        <button
          type="button"
          onClick={() => onFilterChange?.("low")}
          style={pillStyle(activeFilter === "low")}
        >
          Low (&lt; 40)
        </button>

        <button
          type="button"
          onClick={() => onFilterChange?.("medium")}
          style={pillStyle(activeFilter === "medium")}
        >
          Medium (40–69.9)
        </button>

        <button
          type="button"
          onClick={() => onFilterChange?.("high")}
          style={pillStyle(activeFilter === "high")}
        >
          High (≥ 70)
        </button>

        <button
          type="button"
          onClick={() => onFilterChange?.("all")}
          style={{ ...pillStyle(activeFilter === "all"), marginLeft: "auto" }}
        >
          Show all
        </button>
      </div>
    </section>
  );
}
