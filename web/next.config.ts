import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  // On Vercel, vercel.json sends /api to the API before a request reaches this app.
  rewrites: () =>
    process.env.VERCEL
      ? []
      : [
          {
            source: "/api/:path*",
            destination: `${process.env.API_URL ?? "http://127.0.0.1:8000"}/api/:path*`,
          },
        ],
};

export default nextConfig;
