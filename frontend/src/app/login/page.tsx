type LoginPageProps = {
  searchParams?: {
    next?: string;
    error?: string;
  };
};

function safeNext(next: string | undefined): string {
  if (!next) return "/";
  if (next.startsWith("/")) return next;
  return "/";
}

export default function LoginPage({ searchParams }: LoginPageProps) {
  const next = safeNext(searchParams?.next);
  const hasError = searchParams?.error === "1";

  return (
    <main style={{ maxWidth: 420, margin: "80px auto", padding: 24 }}>
      <h1 style={{ marginBottom: 12 }}>Login</h1>
      <p style={{ marginTop: 0, color: "#555" }}>
        Enter the access password to continue.
      </p>
      {hasError ? (
        <p style={{ color: "#b00020", marginTop: 12 }}>
          Invalid password. Try again.
        </p>
      ) : null}
      <form method="post" action="/api/login">
        <input type="hidden" name="next" value={next} />
        <label htmlFor="password" style={{ display: "block", marginTop: 16 }}>
          Password
        </label>
        <input
          id="password"
          name="password"
          type="password"
          required
          style={{
            width: "100%",
            marginTop: 6,
            padding: "10px 12px",
            borderRadius: 6,
            border: "1px solid #ccc",
          }}
        />
        <button
          type="submit"
          style={{
            marginTop: 16,
            padding: "10px 14px",
            borderRadius: 6,
            border: "none",
            background: "#111",
            color: "#fff",
            cursor: "pointer",
          }}
        >
          Continue
        </button>
      </form>
    </main>
  );
}
