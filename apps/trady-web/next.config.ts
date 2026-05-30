import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  async rewrites() {
    const backend = process.env.TRADY_BACKEND_URL ?? "http://127.0.0.1:8000";

    return [
      {
        source: "/broker/:path*",
        destination: `${backend}/broker/:path*`,
      },
      {
        source: "/system/:path*",
        destination: `${backend}/system/:path*`,
      },
      {
        source: "/dashboard/:path*",
        destination: `${backend}/dashboard/:path*`,
      },
      {
        source: "/portfolios/:path*",
        destination: `${backend}/portfolios/:path*`,
      },
      {
        source: "/orders/:path*",
        destination: `${backend}/orders/:path*`,
      },
      {
        source: "/signals/:path*",
        destination: `${backend}/signals/:path*`,
      },
      {
        source: "/risk/:path*",
        destination: `${backend}/risk/:path*`,
      },
      {
        source: "/health",
        destination: `${backend}/health`,
      },
    ];
  },
};

export default nextConfig;