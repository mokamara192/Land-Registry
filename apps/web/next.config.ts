import { fileURLToPath } from 'node:url';

import type { NextConfig } from 'next';

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // Standalone output keeps the production container small.
  output: 'standalone',
  // The workspace root is two levels up; Next needs this to trace monorepo files.
  // fileURLToPath (not URL.pathname) so Windows paths containing spaces resolve.
  outputFileTracingRoot: fileURLToPath(new URL('../../', import.meta.url)),
  typedRoutes: true,
  poweredByHeader: false,
  async headers() {
    return [
      {
        source: '/:path*',
        headers: [
          { key: 'X-Content-Type-Options', value: 'nosniff' },
          { key: 'X-Frame-Options', value: 'DENY' },
          { key: 'Referrer-Policy', value: 'strict-origin-when-cross-origin' },
          // This prototype must never be mistaken for an official service.
          { key: 'X-SL-DLRBVP-Prototype', value: 'true' },
        ],
      },
    ];
  },
};

export default nextConfig;
