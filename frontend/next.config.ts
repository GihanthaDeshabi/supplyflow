import type { NextConfig } from "next";

const identity = process.env.IDENTITY_URL ?? "http://127.0.0.1:8001";
const inventory = process.env.INVENTORY_URL ?? "http://127.0.0.1:8002";
const orders = process.env.ORDERS_URL ?? "http://127.0.0.1:8003";

// Without Docker, Next.js plays the part of the API gateway. The list is explicit, so the
// services' /internal and /metrics routes are never reachable. gateway/nginx.conf mirrors it.
const routes: [string, string][] = [
  ["auth", identity],
  ["users", identity],
  ["customers", identity],
  ["audit/identity", identity],
  ["products", inventory],
  ["categories", inventory],
  ["inventory", inventory],
  ["audit/inventory", inventory],
  ["orders", orders],
  ["reports", orders],
  ["audit/orders", orders],
];

const config: NextConfig = {
  output: process.env.STANDALONE ? "standalone" : undefined,
  poweredByHeader: false,
  async rewrites() {
    return [
      { source: "/api/v1/health/identity", destination: `${identity}/health/ready` },
      { source: "/api/v1/health/inventory", destination: `${inventory}/health/ready` },
      { source: "/api/v1/health/orders", destination: `${orders}/health/ready` },
      ...routes.flatMap(([path, target]) => [
        { source: `/api/v1/${path}`, destination: `${target}/api/v1/${path}` },
        { source: `/api/v1/${path}/:rest*`, destination: `${target}/api/v1/${path}/:rest*` },
      ]),
    ];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Content-Security-Policy", value: "frame-ancestors 'none'; base-uri 'self'; object-src 'none'" },
        ],
      },
    ];
  },
};

export default config;
