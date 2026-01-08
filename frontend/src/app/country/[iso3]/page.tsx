import Link from "next/link";

/**
 * Country detail shape returned by the current API.
 * NOTE:
 * - The API does NOT return `latest.*` or `timeseries` yet.
 * - It returns:
 *   {
 *     iso3,
 *     name,
 *     score: { total, base, event, cyber, weights },
 *     confidence,
 *     coverage,
 *     notes
 *   }
 */
type CountryDetail = {
  iso3: string;
  name: string;
  score?: {
    total?: number;
  };
  confidence?: number;
  notes?: string;
};

function apiBase(): string {
  // Server-side fetch inside Docker uses INTERNAL_API_BASE if available
  return (
    process.env.INTERNAL_API_BASE ??
    process.env.NEXT_PUBLIC_API_BASE ??
    "http://localhost:8000"
  );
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
  if (typeof maybe === "string" && maybe.trim()) {
    return maybe.trim().toUpperCase();
  }
  return null;
}

type PageProps = {
  params: { iso3: string };
};

/**
 * Accept a loose props shape to tolerate Next.js runtime differences
 * without using `any`.
 */
type LoosePageProps = Partial<PageProps> & {
  params?: { iso3?: unknown } | Promise<{ iso3?: unknown }>;
};

export default async function CountryPage(props: LoosePageProps) {
  const maybeParams = props.params ?? props;
  const resolved = await Promise.resolve(maybeParams as { iso3?: unknown });

  const iso3 = normalizeIso3(resolved?.iso3);

  if (!iso3) {
    return (
      <main style={{ maxWidth: 960, margin: "0 auto", padding: 24 }}>
        <Link href="/">← Back</Link>
        <h1>Invalid country code</h1>
        <p>Missing route parameter: iso3</p>
      </main>
    );
  }

  const c = await getCountry(iso3);

  if (!c) {
    return (
      <main style={{ maxWidth: 960, margin: "0 auto", padding: 24 }}>
        <Link href="/">← Back</Link>
        <h1>{iso3}</h1>
        <p>Detail data is not available yet.</p>
      </main>
    );
  }

  // Current API fields (defensive access)
  const risk =
    typeof c.score?.total === "number" ? c.score.total : null;
  const conf =
    typeof c.confidence === "number" ? c.confidence : null;

  return (
    <main style={{ maxWidth: 960, margin: "0 auto", padding: 24 }}>
      <Link href="/">← Back</Link>

      <h1>
        {c.name} ({c.iso3})
      </h1>

      <p>
        Latest:{" "}
        <b>{risk !== null ? risk.toFixed(1) : "N/A"}</b>{" "}
        / {conf !== null ? `${Math.round(conf * 100)}%` : "N/A"}
      </p>

      {c.notes ? (
        <p style={{ color: "#555" }}>{c.notes}</p>
      ) : null}

      {/* Time series is not implemented in the API yet */}
      <h2>Time series</h2>
      <p style={{ color: "#555" }}>Not available yet.</p>
    </main>
  );
}
