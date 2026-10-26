import { redirect } from 'next/navigation';

import { BrandMark } from '@/components/BrandMark';
import { Icon } from '@/components/landing/Icon';
import { getLiveSession } from '@/lib/auth/access';
import { workspaceForPermissions } from '@/lib/auth/permissions';
import { ROLE_DESCRIPTORS, STAFF_SIGN_IN_HREF, roleLabel } from '@/lib/auth/roles';

const ERROR_MESSAGES: Record<string, string> = {
  provider: 'The identity provider refused the sign-in request.',
  state_missing: 'The sign-in attempt expired. Please try again.',
  state_mismatch: 'The sign-in request could not be verified. Please try again.',
  exchange_failed: 'Sign-in could not be completed. Please try again.',
  identity_unavailable: 'Signed in, but the service could not confirm your identity.',
};

const WORKSPACE_NAMES: Record<string, string> = {
  '/officer': 'Officer workspace',
  '/admin': 'National administration',
  '/compliance': 'Compliance workspace',
  '/access/users': 'Access administration',
};

/** Where each portal role usually lands (wording only; permissions decide). */
const ROLE_DESTINATIONS: Record<string, string> = {
  national_admin: 'National administration',
  district_admin: 'Officer workspace',
  legal_finance_compliance: 'Compliance workspace',
  land_officer: 'Officer workspace',
};

export const dynamic = 'force-dynamic';

/** Only same-origin relative paths are forwarded (the login route re-checks this). */
function safeTarget(requested: string | undefined): string {
  if (requested !== undefined && requested.startsWith('/') && !requested.startsWith('//')) {
    return requested;
  }
  return '/portal';
}

export default async function SignInPage({
  searchParams,
}: {
  readonly searchParams: Promise<{ readonly error?: string; readonly redirectTo?: string }>;
}) {
  const params = await searchParams;
  const session = await getLiveSession();
  const target = safeTarget(params.redirectTo);

  // A protected page sent an anonymous visitor here with somewhere to return to:
  // go straight on to the identity provider's sign-in form rather than showing an
  // extra "continue" step. Without redirectTo, or with an error to report, the page
  // renders, so a failed sign-in can never loop back into another attempt.
  if (session === null && params.error === undefined && params.redirectTo !== undefined) {
    redirect(`${STAFF_SIGN_IN_HREF}?redirectTo=${encodeURIComponent(target)}`);
  }
  const errorMessage = params.error ? (ERROR_MESSAGES[params.error] ?? null) : null;
  const staffRoles = ROLE_DESCRIPTORS.filter((d) => d.portal);
  const workspace = session === null ? null : workspaceForPermissions(session.capabilities);

  return (
    <div className="auth-layout">
      {/* The sign-in card comes first in the document so it holds the page's h1
          before any h2; CSS places the explanatory panel on its left on wide screens. */}
      <section className="auth-card" aria-labelledby="auth-title">
        <div className="auth-card__brand">
          <BrandMark size={52} />
        </div>
        <h1 id="auth-title" className="auth-card__title">
          Sign in
        </h1>
        <p className="auth-card__subtitle">SL-DLRBVP registry portal</p>

        {errorMessage !== null && (
          <div className="notice notice--error" role="alert">
            <strong>Sign-in failed.</strong> {errorMessage}
          </div>
        )}

        {session !== null ? (
          <div className="auth-card__body">
            <p>
              You are signed in as <strong>{session.fullName ?? session.username}</strong>
              {' '}({roleLabel(session.primaryRole)}).
            </p>
            {workspace !== null ? (
              <a className="button button--lg button--block" href={workspace}>
                Continue to {WORKSPACE_NAMES[workspace]}
              </a>
            ) : (
              <p className="notice" role="note">
                Your account currently holds no staff permission (a staff role needs an active
                membership with a jurisdiction), so the portal has no workspace for it.
              </p>
            )}
            <a className="button button--secondary button--block" href="/api/auth/logout">
              Sign out
            </a>
          </div>
        ) : (
          <div className="auth-card__body">
            <p>
              You will continue to the SL-DLRBVP identity provider to enter your username and
              password, then return here.
            </p>
            <a
              className="button button--lg button--block"
              href={`${STAFF_SIGN_IN_HREF}?redirectTo=${encodeURIComponent(target)}`}
            >
              Sign in with SL-DLRBVP account
              <Icon name="arrow" size={20} />
            </a>
            <ul className="auth-card__assurances">
              <li>
                <Icon name="key" size={18} /> OpenID Connect with PKCE
              </li>
              <li>
                <Icon name="shield" size={18} /> Tokens never reach the browser
              </li>
            </ul>
          </div>
        )}

        <div className="notice auth-card__demo" role="note">
          <strong>Prototype accounts.</strong> All accounts are synthetic, for example{' '}
          <code>fatmata.officer</code>, <code>saidu.district</code> and{' '}
          <code>admin.national</code>. They share the password set in{' '}
          <code>KEYCLOAK_DEMO_USER_PASSWORD</code> in <code>.env</code>.
        </div>
      </section>

      <section className="auth-intro" aria-labelledby="auth-intro-title">
        <p className="section__eyebrow section__eyebrow--light">Registry staff</p>
        <h2 id="auth-intro-title" className="auth-intro__title">
          One sign-in for every registry role
        </h2>
        <p className="auth-intro__text">
          Sign in with your SL-DLRBVP account. The portal asks the registry for your current
          permissions and jurisdiction and opens the matching workspace.
        </p>
        <ul className="auth-roles">
          {staffRoles.map((d) => (
            <li key={d.role} className="auth-roles__item">
              <span className="auth-roles__name">{d.label}</span>
              <span className="auth-roles__arrow" aria-hidden="true">
                <Icon name="arrow" size={18} />
              </span>
              <span className="auth-roles__dest">
                {ROLE_DESTINATIONS[d.role] ?? ''}
              </span>
            </li>
          ))}
        </ul>
        <p className="auth-intro__foot">
          Citizens and surveyors use the SL-DLRBVP mobile application.
        </p>
      </section>
    </div>
  );
}
