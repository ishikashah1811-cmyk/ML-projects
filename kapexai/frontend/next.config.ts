import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // The page also works when opened as http://127.0.0.1:3000; Next.js only allows localhost by default.
  allowedDevOrigins: ["127.0.0.1"],
  // Some browsers and tools ask for /favicon.ico even when the page declares an icon.
  async rewrites() {
    return [{ source: "/favicon.ico", destination: "/icon.svg" }];
  },
};

export default nextConfig;
