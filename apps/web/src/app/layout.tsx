import type { Metadata } from 'next';
import Link from 'next/link';
import type { ReactNode } from 'react';

import { BrandMark } from '@/components/BrandMark';
import { PrototypeBanner } from '@/components/PrototypeBanner';
import { getLiveSession } from '@/lib/auth/access';
import { workspaceForPermissions } from '@/lib/auth/permissions';
import { STAFF_SIGN_IN_HREF, roleLabel } from '@/lib/auth/roles';

import './globals.css';

export const metadata: Metadata = {
  title: 'SL-DLRBVP — Digital Land Registry & Blockchain Verification (Prototype)',
  description:
    'Sierra Leone Digital Land Registry & Blockchain Verification Platform. PROTOTYPE: ' +
    'demonstration system with synthetic data. Does not legally register land.',
  robots: { index: false, follow: false },
};

export default async function RootLayout({ children }: { readonly children: ReactNode }) {
  // Navigation only: the header reflects the session, it does not grant anything.
  // PR2-M1: the workspace link follows the CURRENT permissions, not the role name.
  const session = await getLiveSession();
  const workspace = session === null ? null : workspaceForPermissions(session.capabilities);

  return (
    <html lang="en">
      <body>
        <PrototypeBanner />
        <header className="site-header">
          <div className="site-header__inner">
            <Link href="/" className="brand" aria-label="SL-DLRBVP home">
              <BrandMark size={42} />
              <span className="brand__text">
                <span className="brand__name">SL-DLRBVP</span>
                <span className="brand__subtitle">
                  Digital Land Registry &amp; Blockchain Verification Platform
                </span>
              </span>
            </Link>

            <nav className="site-nav" aria-label="Main">
              <Link href="/">Home</Link>
              <Link href="/verify">Verify a certificate</Link>
              <Link href="/status">System status</Link>
            </nav>

            <div className="site-header__account">
              {session === null ? (
                <a className="button button--gold" href={STAFF_SIGN_IN_HREF}>
                  Staff sign in
                </a>
              ) : (
                <>
                  <span className="account-chip">
                    <span className="account-chip__name">{session.fullName ?? session.username}</span>
                    <span className="account-chip__role">{roleLabel(session.primaryRole)}</span>
                  </span>
                  {workspace !== null && (
                    <a className="button button--gold" href={workspace}>
                      My workspace
                    </a>
                  )}
                  <a className="button button--ghost" href="/api/auth/logout">
                    Sign out
                  </a>
                </>
              )}
            </div>
          </div>
        </header>

        <main className="site-main">{children}</main>

        <footer className="site-footer">
          <div className="site-footer__inner">
            <div className="site-footer__brand">
              <p className="site-footer__name">SL-DLRBVP</p>
              <p>
                Sierra Leone Digital Land Registry &amp; Blockchain Verification Platform.
                Secure Land. Verified Ownership. Transparent Transactions.
              </p>
            </div>
            <nav className="site-footer__links" aria-label="Footer">
              <Link href="/verify">Verify a certificate</Link>
              <Link href="/status">System status</Link>
              <a href={STAFF_SIGN_IN_HREF}>Staff sign in</a>
            </nav>
          </div>
          <p className="site-footer__legal">
            Prototype Release 1 · release candidate PR1-RC1 · PROTOTYPE &mdash; NOT A LEGALLY
            BINDING LAND TITLE · Issued under the placeholder
            label &ldquo;SL-DLRBVP Prototype Registry Authority&rdquo;. No real authority&rsquo;s
            name or branding is used. Synthetic data only.
          </p>
        </footer>
      </body>
    </html>
  );
}
