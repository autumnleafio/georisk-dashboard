import Link from "next/link";
import type { CountrySummary } from "@/components/DashboardClient";

type Props = {
  countries: CountrySummary[];
  topN?: number;
  heightPx?: number;
};

const DISPLAY_NAME_OVERRIDES: Record<string, string> = {
  "Russian Federation": "Russia",
  "Iran, Islamic Rep.": "Iran",
  "Korea, Rep.": "South Korea",
  "Korea, Dem. People's Rep.": "North Korea",
  "Syrian Arab Republic": "Syria",
  "Venezuela, RB": "Venezuela",
  "Egypt, Arab Rep.": "Egypt",
  "Gambia, The": "Gambia",
  "Bahamas, The": "Bahamas",
  "Yemen, Rep.": "Yemen",
  "Congo, Dem. Rep.": "DR Congo",
  "Congo, Rep.": "Republic of the Congo",
  "Lao PDR": "Laos",
  "Kyrgyz Republic": "Kyrgyzstan",
  "Slovak Republic": "Slovakia",
  Turkiye: "Turkey",
};

function displayName(name: string): string {
  return DISPLAY_NAME_OVERRIDES[name] ?? name;
}

/**
 * Return a label for risk tiers used in the dashboard.
 */
function riskTier(score: number): "High" | "Medium" | "Low" {
  if (score >= 70) return "High";
  if (score >= 40) return "Medium";
  return "Low";
}

/**
 * Basic badge style for risk tier.
 * Uses system colors (Canvas/CanvasText) so it works in dark mode too.
 */
function badgeStyle(tier: "High" | "Medium" | "Low"): React.CSSProperties {
  // Keep it simple without Tailwind: slightly different backgrounds.
  const base: React.CSSProperties = {
    display: "inline-block",
    borderRadius: 999,
    padding: "2px 8px",
    fontSize: 12,
    lineHeight: 1.4,
    border: "1px solid rgba(127,127,127,0.35)",
    color: "CanvasText",
    background: "Canvas",
    whiteSpace: "nowrap",
  };

  if (tier === "High")
    return { ...base, background: "rgba(220, 38, 38, 0.12)" };
  if (tier === "Medium")
    return { ...base, background: "rgba(245, 158, 11, 0.12)" };
  return { ...base, background: "rgba(16, 185, 129, 0.12)" };
}

export default function TopRiskPanel({ countries, topN = 8, heightPx }: Props) {
  // Show the "highest risk" countries regardless of current filter.
  const top = [...countries]
    .sort((a, b) => b.risk_score - a.risk_score)
    .slice(0, topN);

  return (
    <aside
      style={{
        border: "1px solid rgba(127,127,127,0.35)",
        borderRadius: 16,
        padding: 14,
        background: "Canvas",
        color: "CanvasText",
        height: heightPx ? `${heightPx}px` : undefined,
        display: "flex",
        flexDirection: "column",
      }}
      aria-label="Top risk countries"
    >
      <div style={{ display: "flex", alignItems: "baseline", gap: 8 }}>
        <h2 style={{ fontSize: 14, margin: 0 }}>Top Risks</h2>
        <span style={{ fontSize: 12, opacity: 0.7 }}>
          Top {top.length} by risk score
        </span>
      </div>

      <div
        style={{
          marginTop: 10,
          display: "grid",
          gap: 10,
          overflowY: "auto",
          paddingRight: 2,
          flex: "1 1 auto",
        }}
      >
        {top.map((c) => {
          const tier = riskTier(c.risk_score);
          return (
            <div
              key={c.iso3}
              style={{
                display: "grid",
                gridTemplateColumns: "1fr auto",
                gap: 10,
                alignItems: "center",
                padding: 10,
                borderRadius: 12,
                border: "1px solid rgba(127,127,127,0.20)",
                background: "rgba(127,127,127,0.06)",
              }}
            >
              <div style={{ minWidth: 0 }}>
                <div style={{ fontSize: 13, fontWeight: 700, lineHeight: 1.2 }}>
                  <Link
                    href={`/country/${c.iso3}`}
                    style={{ color: "CanvasText", textDecoration: "none" }}
                  >
                    {displayName(c.name)}
                  </Link>
                </div>
                <div style={{ fontSize: 12, opacity: 0.8, marginTop: 4 }}>
                  {c.iso3} · Conf {Math.round(c.confidence * 100)}%
                </div>
              </div>

              <div style={{ display: "grid", justifyItems: "end", gap: 6 }}>
                <div style={{ fontSize: 18, fontWeight: 800, lineHeight: 1 }}>
                  {c.risk_score.toFixed(1)}
                </div>
                <span style={badgeStyle(tier)}>{tier}</span>
              </div>
            </div>
          );
        })}
      </div>
    </aside>
  );
}
