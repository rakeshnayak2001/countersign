import type { NextConfig } from "next";

/** Where the API lives. It is public: the browser calls it directly. */
const LIVE_API = "https://countersign-api-liart.vercel.app";

const config: NextConfig = {
  env: {
    NEXT_PUBLIC_API_URL:
      process.env.NEXT_PUBLIC_API_URL || (process.env.VERCEL ? LIVE_API : "http://localhost:8000"),
  },
  poweredByHeader: false,
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
        ],
      },
    ];
  },
};

export default config;
