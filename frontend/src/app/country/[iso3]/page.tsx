import Link from "next/link";

type CountryDetail = {
  iso3: string;
  name: string;
  latest: { risk_score: number; confidence: number };
  timeseries: { period: string; risk_score: number }[];
};

function apiBase(): string {
  return process.env.INTERNAL_API_BASE ?? "http://localhost:8000";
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

function normalizeIso3(maybe: unknown): string | null {
  if (typeof maybe === "string" && maybe.trim()) return maybe.trim().toUpperCase();
  return null;
}

type PageProps = {
  params: { iso3: string };
};

// Next.js の挙動差分に耐えるため props を union で受ける（any禁止）
type LoosePageProps = Partial<PageProps> & {
  params?: { iso3?: unknown } | Promise<{ iso3?: unknown }>;
};

export default async function CountryPage(props: LoosePageProps) {
  const maybeParams = props.params ?? props;
  const resolved = await Promise.resolve(maybeParams as { iso3?: unknown });

  const iso3 = normalizeIso3((resolved as { iso3?: unknown })?.iso3);

  if (!iso3) {
    return (
      <main style={{ maxWidth: 960, margin: "0 auto", padding: 24 }}>
        <Link href="/">← Back</Link>
        <h1>Invalid country code</h1>
        <p>Missing route param: iso3</p>
      </main>
    );
  }

  const c = await getCountry(iso3);

  if (!c) {
    return (
      <main style={{ maxWidth: 960, margin: "0 auto", padding: 24 }}>
        <Link href="/">← Back</Link>
        <h1>{iso3}</h1>
        <p>Detail data is not available yet (ETL has not generated this country).</p>
      </main>
    );
  }

  return (
    <main style={{ maxWidth: 960, margin: "0 auto", padding: 24 }}>
      <Link href="/">← Back</Link>
      <h1>
        {c.name} ({c.iso3})
      </h1>
      <p>
        Latest: <b>{c.latest.risk_score.toFixed(1)}</b> / {Math.round(c.latest.confidence * 100)}%
      </p>

      <h2>Time series</h2>
      <ul>
        {c.timeseries.map((t) => (
          <li key={t.period}>
            {t.period}: {t.risk_score.toFixed(1)}
          </li>
        ))}
      </ul>
    </main>
  );
}
