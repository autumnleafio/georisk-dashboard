import DashboardClient, {
  type CountrySummary,
} from "@/components/DashboardClient";
import Link from "next/link";

type Meta = {
  dataset_version: string;
  as_of: string;
  last_updated_utc: string;
  coverage: { start: string; end: string };
  notes: string[];
};

function apiBase(): string {
  // Server-side fetch (Docker内) は INTERNAL_API_BASE が効く
  return (
    process.env.INTERNAL_API_BASE ??
    process.env.NEXT_PUBLIC_API_BASE ??
    "http://localhost:8000"
  );
}

async function getMeta(): Promise<Meta> {
  const base = apiBase();
  const res = await fetch(`${base}/meta`, { cache: "no-store" });
  if (!res.ok) throw new Error("Failed to fetch meta");
  return res.json();
}

async function getCountries(asOf?: string): Promise<CountrySummary[]> {
  const base = apiBase();
  const url = asOf
    ? `${base}/countries?as_of=${encodeURIComponent(asOf)}`
    : `${base}/countries`;
  const res = await fetch(url, { cache: "no-store" });
  if (!res.ok) throw new Error("Failed to fetch countries");
  return res.json();
}

type NewsItem = {
  iso3: string;
  country: string;
  date: string;
  headline: string;
  source?: string;
};

async function getNews(asOf?: string): Promise<NewsItem[]> {
  const base = apiBase();
  const url = asOf
    ? `${base}/news?as_of=${encodeURIComponent(asOf)}`
    : `${base}/news`;
  const res = await fetch(url, { cache: "no-store" });
  if (!res.ok) return [];
  return res.json();
}

export default async function HomePage() {
  const meta = await getMeta();
  const [countries, news] = await Promise.all([
    getCountries(meta.as_of),
    getNews(meta.as_of),
  ]);

  return (
    <main style={{ maxWidth: 1280, margin: "0 auto", padding: 24 }}>
      <h1 style={{ margin: 0 }}>
        <Link
          href="/"
          style={{ textDecoration: "none", color: "inherit" }}
          title="Refresh"
        >
          GeoRisk Dashboard
        </Link>
      </h1>
      <p style={{ marginTop: 6, color: "#555" }}>
        As-of: <b>{meta.as_of}</b> / Updated: {meta.last_updated_utc}
      </p>

      <DashboardClient
        initialCountries={countries}
        initialNews={news}
        initialAsOf={meta.as_of}
      />
    </main>
  );
}
