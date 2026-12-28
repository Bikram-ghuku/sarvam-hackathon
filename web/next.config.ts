import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  // deploy/: served under /setu on the shared server; empty in development
  basePath: process.env.NEXT_PUBLIC_BASE_PATH ?? "",
  cacheComponents: true,
  devIndicators: false,
  // other devices on the local network (see README: "Test on your network")
  allowedDevOrigins: ["10.124.0.108", "*.local"],
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
