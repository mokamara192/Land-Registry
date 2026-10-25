import { fileURLToPath } from 'node:url';

import type { NextConfig } from 'next';

/**
 * Content-Security-Policy (PR1-M10).
 *
 * Every page is server-rendered; there are no client components and no
 * third-party origins. Sign-in and sign-out are top-level GET navigations to
 * the identity provider, not form posts, so `form-action 'self'` holds.
 *
 * PR1 LIMITATION: Next.js App Router emits inline bootstrap scripts, so
 * script-src needs 'unsafe-inline'. A nonce-based policy (per-request nonces
 * from middleware) is production hardening, recorded in SECURITY.md. The dev
 * server additionally needs 'unsafe-eval' for React Refresh; production builds
 * never get it.
 */
const isDevelopment = process.env.NODE_ENV !== 'production';
const contentSecurityPolicy = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${isDevelopment ? " 'unsafe-eval'" : ''}`,
  "style-src 'self' 'unsafe-inline'",
  // QR codes are inline data: SVG images produced by the API.
  "img-src 'self' data:",
  "font-src 'self'",
  "connect-src 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
  "base-uri 'self'",
  "object-src 'none'",
].join('; ');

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
          { key: 'Content-Security-Policy', value: contentSecurityPolicy },
          {
            key: 'Permissions-Policy',
            value: 'camera=(), microphone=(), geolocation=(), payment=(), usb=()',
          },
          { key: 'Cross-Origin-Opener-Policy', value: 'same-origin' },
          // No Strict-Transport-Security: PR1 serves plain HTTP on localhost, where
          // browsers ignore HSTS. A TLS-terminating proxy sets it in a real
          // deployment (SECURITY.md, PR1-M10).
          // This prototype must never be mistaken for an official service.
          { key: 'X-SL-DLRBVP-Prototype', value: 'true' },
        ],
      },
    ];
  },
};

export default nextConfig;
