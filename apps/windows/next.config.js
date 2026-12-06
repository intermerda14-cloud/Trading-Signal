/** @type {import('next').NextConfig} */
const BACKEND = process.env.ST_BACKEND_URL || "http://127.0.0.1:8000";

const nextConfig = {
  reactStrictMode: true,
  // Same-origin proxy to FastAPI -> no CORS changes needed on backend.
  async rewrites() {
    return [{ source: "/api/v1/:path*", destination: `${BACKEND}/api/v1/:path*` }];
  },
};
module.exports = nextConfig;
