import type React from "react";

type CountrySummary = {
  iso3: string;
  name: string;
  risk_score: number;
  confidence: number;
  cyber_score?: number;
  cyber_coverage?: boolean;
};

type RiskFilter = "high" | "medium" | "low";

type Props = {
  countries: CountrySummary[];
  activeFilters?: RiskFilter[];
  onToggleFilter?: (f: RiskFilter) => void;
  onSelectAll?: () => void;
};

const ALL_FILTERS: RiskFilter[] = ["low", "medium", "high"];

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
function pillStyle(
  active: boolean,
  tone: RiskFilter | "all",
): React.CSSProperties {
  const colors: Record<RiskFilter | "all", string> = {
    low: "#22c55e",
    medium: "#f59e0b",
    high: "#ef4444",
    all: "#1f2937",
  };
  const accent = colors[tone];
  return {
    border: `1px solid ${active ? accent : "#e5e7eb"}`,
    background: active ? "rgba(15, 23, 42, 0.92)" : "#ffffff",
    color: active ? "#f8fafc" : "#111827",
    borderRadius: 999,
    padding: "6px 12px",
    cursor: "pointer",
    fontSize: 12,
    lineHeight: 1.2,
    display: "inline-flex",
    alignItems: "center",
    gap: 6,
    boxShadow: active ? "0 0 0 2px rgba(15, 23, 42, 0.2)" : "none",
  };
}

function dotStyle(tone: RiskFilter | "all", active: boolean) {
  const colors: Record<RiskFilter | "all", string> = {
    low: "#22c55e",
    medium: "#f59e0b",
    high: "#ef4444",
    all: "#1f2937",
  };
  return {
    width: 8,
    height: 8,
    borderRadius: 999,
    background: colors[tone],
    boxShadow: active ? `0 0 0 2px ${colors[tone]}33` : "none",
  };
}

export default function DashboardKpi({
  countries,
  activeFilters = ALL_FILTERS,
  onToggleFilter,
  onSelectAll,
}: Props) {
  const selected = new Set(activeFilters);
  const isAllSelected = selected.size === ALL_FILTERS.length;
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
  const cyberCountries = countries.filter((c) => c.cyber_coverage).length;
  const cyberAvg =
    cyberCountries === 0
      ? 0
      : countries.reduce((acc, c) => {
          if (!c.cyber_coverage) return acc;
          return acc + (typeof c.cyber_score === "number" ? c.cyber_score : 0);
        }, 0) / cyberCountries;

  return (
    <section style={{ margin: "14px 0 18px" }}>
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))",
          gap: 12,
        }}
      >
        <div
          role="button"
          tabIndex={0}
          onClick={() => onSelectAll?.()}
          onKeyDown={(e) => (e.key === "Enter" ? onSelectAll?.() : null)}
          style={cardStyle(isAllSelected)}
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
          onClick={() => onToggleFilter?.("high")}
          onKeyDown={(e) =>
            e.key === "Enter" ? onToggleFilter?.("high") : null
          }
          style={cardStyle(selected.has("high"))}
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
          <div style={{ fontSize: 12, color: "#374151" }}>
            Countries with APT attribution
          </div>
          <div style={{ fontSize: 32, fontWeight: 800, lineHeight: 1.1 }}>
            {cyberCountries}
          </div>
          <div style={{ fontSize: 12, color: "#374151", marginTop: 6 }}>
            Avg proxy score {formatNumber(cyberAvg, 1)}
          </div>
        </div>
      </div>

      {/* Small filter shortcut row */}
      <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
        <button
          type="button"
          onClick={() => onToggleFilter?.("low")}
          style={pillStyle(selected.has("low"), "low")}
        >
          <span style={dotStyle("low", selected.has("low"))} />
          Low (&lt; 40)
        </button>

        <button
          type="button"
          onClick={() => onToggleFilter?.("medium")}
          style={pillStyle(selected.has("medium"), "medium")}
        >
          <span style={dotStyle("medium", selected.has("medium"))} />
          Medium (40–69.9)
        </button>

        <button
          type="button"
          onClick={() => onToggleFilter?.("high")}
          style={pillStyle(selected.has("high"), "high")}
        >
          <span style={dotStyle("high", selected.has("high"))} />
          High (≥ 70)
        </button>

        <button
          type="button"
          onClick={() => onSelectAll?.()}
          style={{
            ...pillStyle(isAllSelected, "all"),
            marginLeft: "auto",
          }}
        >
          <span style={dotStyle("all", isAllSelected)} />
          Show all
        </button>
      </div>
    </section>
  );
}
