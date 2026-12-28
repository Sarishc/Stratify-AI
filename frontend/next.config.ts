import type { NextConfig } from "next";

// The browser only ever talks to this origin, so the session cookie is first-party and needs no CORS.
// In the containers, Caddy sends /api straight to the backend and this rewrite is unused.
const api = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

const config: NextConfig = {
  output: "standalone",
  outputFileTracingRoot: import.meta.dirname,
  poweredByHeader: false,
  reactStrictMode: true,
  // The defaults (10 MB, 30 s) are below what the API accepts for a batch of files.
  experimental: { proxyClientMaxBodySize: "101mb", proxyTimeout: 120_000 },
  rewrites: async () => [{ source: "/api/:path*", destination: `${api}/api/:path*` }],
  headers: async () => [
    {
      source: "/((?!api/).*)",
      headers: [
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "X-Frame-Options", value: "DENY" },
        { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
        { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
      ],
    },
  ],
};
export default config;
