import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  async rewrites() {
    const internalApiBase =
      process.env.INTERNAL_API_BASE ?? "http://api:8000";
    return [
      {
        source: "/api/:path*",
        destination: `${internalApiBase}/:path*`,
      },
    ];
  },
};

export default nextConfig;
