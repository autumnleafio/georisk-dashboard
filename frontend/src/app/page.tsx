import WorldMapLeaflet from "@/components/WorldMapLeaflet";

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
    <main style={{ maxWidth: 1200, margin: "0 auto", padding: 24 }}>
      <h1>GeoRisk Dashboard (Dev)</h1>
      <p style={{ marginTop: 0, color: "#444" }}>
        Server-side fetch uses INTERNAL_API_BASE when running in Docker.
      </p>

      {/* === Dashboard map (top half) === */}
      <section style={{ margin: "16px 0 18px" }}>
        <WorldMapLeaflet countries={countries} heightPx={560} />
      </section>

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
          {countries.map((c) => (
            <tr key={c.iso3}>
              <td>
                <a href={`/country/${c.iso3}`}>{c.name}</a>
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
    </main>
  );
}
