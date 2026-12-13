import type { NextConfig } from "next";

const config: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  // In AWS the load balancer routes /api/* to the API service before requests reach
  // this app. Locally there is no load balancer, so Next proxies /api/* instead.
  // Either way the browser sees one origin, so the session cookie stays first-party.
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${process.env.API_ORIGIN || "http://localhost:8000"}/api/:path*`,
      },
    ];
  },
};

export default config;
