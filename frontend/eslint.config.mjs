import next from "eslint-config-next/core-web-vitals";
import ts from "eslint-config-next/typescript";

const config = [
  ...next, ...ts,
  // Document pages come from the authenticated API; the image optimizer must not fetch or cache them.
  // Full page loads after signing in, out or switching organization are deliberate: they clear all cached data.
  { rules: { "@next/next/no-img-element": "off", "@next/next/no-location-assign-relative-destination": "off" } },
  { ignores: [".next/", "node_modules/", "lib/api-types.ts", "next-env.d.ts", "playwright-report/", "test-results/"] },
];
export default config;
