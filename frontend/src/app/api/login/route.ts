import { NextResponse } from "next/server";

const AUTH_COOKIE = "gd_auth";

function safeNext(next: string | null): string {
  if (!next) return "/";
  if (next.startsWith("/")) return next;
  return "/";
}

export async function POST(req: Request) {
  const form = await req.formData();
  const password = String(form.get("password") ?? "");
  const nextParam = form.get("next");
  const next = safeNext(typeof nextParam === "string" ? nextParam : null);
  const expected = process.env.APP_AUTH_PASSWORD;

  if (!expected) {
    return NextResponse.json(
      { error: "APP_AUTH_PASSWORD is not set" },
      { status: 500 },
    );
  }

  if (password !== expected) {
    const url = new URL("/login", req.url);
    url.searchParams.set("error", "1");
    url.searchParams.set("next", next);
    return NextResponse.redirect(url, 303);
  }

  const res = NextResponse.redirect(new URL(next, req.url), 303);
  res.cookies.set(AUTH_COOKIE, "1", {
    httpOnly: true,
    sameSite: "lax",
    path: "/",
    maxAge: 60 * 60 * 24 * 7,
  });
  return res;
}
