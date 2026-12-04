import DailyRisk, { type DailySnapshot } from "@/components/DailyRisk";
import DashboardClient, {
  type CountrySummary,
} from "@/components/DashboardClient";
import TitleRefresh from "@/components/TitleRefresh";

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

async function getMeta(): Promise<Meta | null> {
  const base = apiBase();
  const res = await fetch(`${base}/meta`, { cache: "no-store" });
  if (res.status === 404) return null;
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

async function getDailySnapshot(): Promise<DailySnapshot | null> {
  const res = await fetch(`${apiBase()}/daily-risk`, { cache: "no-store" });
  if (res.status === 404) return null;
  if (!res.ok) throw new Error("Failed to fetch the daily export");
  return res.json();
}

async function getHistoricalSnapshot() {
  const meta = await getMeta();
  if (!meta) return null;
  const [countries, news] = await Promise.all([
    getCountries(meta.as_of),
    getNews(meta.as_of),
  ]);
  return { asOf: meta.as_of, countries, news };
}

export default async function HomePage() {
  const [daily, historical] = await Promise.allSettled([
    getDailySnapshot(),
    getHistoricalSnapshot(),
  ]);
  const snapshot = daily.status === "fulfilled" ? daily.value : null;
  const baseline = historical.status === "fulfilled" ? historical.value : null;
  const utcToday = new Date().toISOString().slice(0, 10);
  const stale = snapshot
    ? Date.parse(utcToday) - Date.parse(snapshot.as_of) > 2 * 86_400_000
    : false;

  return (
    <main style={{ maxWidth: 1280, margin: "0 auto", padding: 24 }}>
      <h1 style={{ margin: 0 }}>
        <TitleRefresh title="GeoRisk Dashboard" />
      </h1>
      {snapshot ? (
        <DailyRisk key={snapshot.as_of} snapshot={snapshot} stale={stale} />
      ) : (
        <p>
          {daily.status === "rejected"
            ? "The daily export could not be loaded."
            : "The first daily risk export is pending."}
        </p>
      )}
      {baseline && (
        <section aria-label="Historical risk index">
          <h2>Historical risk index</h2>
          <DashboardClient
            initialCountries={baseline.countries}
            initialNews={baseline.news}
            initialAsOf={baseline.asOf}
          />
        </section>
      )}
      {historical.status === "rejected" && (
        <p>The historical index could not be loaded.</p>
      )}
    </main>
  );
}
