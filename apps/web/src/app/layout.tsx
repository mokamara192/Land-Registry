import type { Metadata } from 'next';
import Link from 'next/link';
import type { ReactNode } from 'react';

import { PrototypeBanner } from '@/components/PrototypeBanner';

import './globals.css';

export const metadata: Metadata = {
  title: 'SL-DLRBVP — Prototype Release 1',
  description:
    'Sierra Leone Digital Land Registry & Blockchain Verification Platform. PROTOTYPE: ' +
    'demonstration system with synthetic data. Does not legally register land.',
  robots: { index: false, follow: false },
};

export default function RootLayout({ children }: { readonly children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <PrototypeBanner />
        <header className="site-header">
          <div className="site-header__inner">
            <div>
              <p className="site-header__title">SL-DLRBVP</p>
              <p className="site-header__subtitle">
                Digital Land Registry &amp; Blockchain Verification Platform
              </p>
            </div>
            <div>
              <p className="site-header__tagline">
                Secure Land. Verified Ownership. Transparent Transactions.
              </p>
              <nav className="site-header__nav" aria-label="Main">
                <Link href="/">Home</Link>
                <Link href="/verify">Verify a certificate</Link>
              </nav>
            </div>
          </div>
        </header>
        <main className="site-main">{children}</main>
        <footer className="site-footer">
          <p>
            Prototype Release 1 · release candidate PR1-RC1 · PROTOTYPE &mdash; NOT A LEGALLY
            BINDING LAND TITLE · Issued under the placeholder
            label &ldquo;SL-DLRBVP Prototype Registry Authority&rdquo;. No real authority&rsquo;s
            name or branding is used.
          </p>
        </footer>
      </body>
    </html>
  );
}
