import type { NextConfig } from "next";

// Built as plain static files ("static export") that the FastAPI server
// serves, so the whole app deploys as ONE service.
const nextConfig: NextConfig = {
  output: "export",
  images: { unoptimized: true },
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
