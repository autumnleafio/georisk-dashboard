type CountryDetail = {
  iso3: string;
  name: string;
  latest: { risk_score: number; confidence: number };
  timeseries: Array<{
    period: string;
    risk_score: number;
    drivers?: Record<string, number>;
  }>;
  notes?: string;
};

async function getCountry(iso3: string): Promise<CountryDetail> {
  const base = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";
  const res = await fetch(`${base}/countries/${iso3}`, { cache: "no-store" });
  if (!res.ok) throw new Error("Failed to fetch country detail");
  return res.json();
}

export default async function CountryPage({ params }: { params: { iso3: string } }) {
  const iso3 = params.iso3.toUpperCase();
  const c = await getCountry(iso3);

  return (
    <main style={{ maxWidth: 960, margin: "0 auto", padding: 24, fontFamily: "system-ui, -apple-system, sans-serif" }}>
      <p style={{ marginTop: 0 }}>
        <a href="/" style={{ color: "#0b57d0", textDecoration: "none" }}>← Back</a>
      </p>

      <h1 style={{ fontSize: 28, marginBottom: 8 }}>{c.name} ({c.iso3})</h1>
      <p style={{ marginTop: 0, color: "#444" }}>
        Latest score: <b>{c.latest.risk_score.toFixed(1)}</b> &nbsp;|&nbsp; Confidence: <b>{Math.round(c.latest.confidence * 100)}%</b>
      </p>

      <h2 style={{ fontSize: 18, marginTop: 24 }}>Time series</h2>
      <table style={{ width: "100%", borderCollapse: "collapse", marginTop: 8 }}>
        <thead>
          <tr>
            <th style={{ textAlign: "left", borderBottom: "1px solid #ddd", padding: "10px 8px" }}>Period</th>
            <th style={{ textAlign: "right", borderBottom: "1px solid #ddd", padding: "10px 8px" }}>Risk score</th>
          </tr>
        </thead>
        <tbody>
          {c.timeseries.map((p) => (
            <tr key={p.period}>
              <td style={{ borderBottom: "1px solid #eee", padding: "10px 8px" }}>{p.period}</td>
              <td style={{ borderBottom: "1px solid #eee", padding: "10px 8px", textAlign: "right" }}>
                {p.risk_score.toFixed(1)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {c.notes ? (
        <>
          <h2 style={{ fontSize: 18, marginTop: 24 }}>Notes</h2>
          <p style={{ color: "#444" }}>{c.notes}</p>
        </>
      ) : null}
    </main>
  );
}
