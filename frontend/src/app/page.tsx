import DashboardClient from "@/components/DashboardClient";

type Country = {
  iso3: string;
  name: string;
  risk_score: number;
  confidence: number;
};

function apiBase(): string {
  return (
    process.env.INTERNAL_API_BASE ??
    process.env.NEXT_PUBLIC_API_BASE ??
    "http://localhost:8000"
  );
}

async function getCountries(): Promise<Country[]> {
  const base = apiBase();
  const res = await fetch(`${base}/countries`, { cache: "no-store" });
  if (!res.ok) throw new Error("Failed to fetch countries");
  return res.json();
}

export default async function HomePage() {
  const countries = await getCountries();

  return (
    <main
      style={{
        width: "100%",
        maxWidth: 1600,
        margin: "0 auto",
        padding: "24px 32px",
      }}
    >
      <h1>GeoRisk Dashboard</h1>
      <p style={{ marginTop: 4, color: "#666", fontSize: 13 }}>
        Global geopolitical risk overview based on curated indicators.
      </p>

      {/* Client-side interactive dashboard (KPI filter + map + table) */}
      <DashboardClient countries={countries} />
    </main>
  );
}
