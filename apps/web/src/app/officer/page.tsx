import { requireAnyRole } from '@/lib/auth/guard';
import { authenticatedFetch } from '@/lib/auth/apiClient';

export const dynamic = 'force-dynamic';

interface ScopeResponse {
  readonly area: string;
  readonly granted: boolean;
  readonly rolesPermitted: readonly string[];
  readonly capabilities: readonly string[];
  readonly availableFromMilestone: string;
  readonly note: string;
}

/**
 * Officer portal landing page.
 *
 * Guarded twice, deliberately. `requireAnyRole` gives a signed-out or
 * wrong-role visitor a sensible redirect; the API call below is the actual
 * authorisation check, and it would return 403 even if the guard were bypassed.
 */
export default async function OfficerPage() {
  const session = await requireAnyRole(['land_officer', 'district_admin'], '/officer');
  const scope = await authenticatedFetch<ScopeResponse>('/api/v1/officer/scope');

  return (
    <>
      <h1 className="page-title">Officer portal</h1>
      <p className="page-intro">
        Signed in as <strong>{session.username}</strong> ·{' '}
        {session.roles.map((r) => r.replace('_', ' ')).join(', ')}
      </p>

      <div className="card">
        <h2>Server authorisation check</h2>
        {scope.ok && scope.data !== null ? (
          <>
            <p>
              The API confirmed access to the <strong>{scope.data.area}</strong> area for roles{' '}
              {scope.data.rolesPermitted.join(', ')}.
            </p>
            <p className="notice">{scope.data.note}</p>
          </>
        ) : (
          <div className="notice notice--error">
            <strong>The API refused or could not be reached.</strong> {scope.error}
          </div>
        )}
      </div>

      <div className="card">
        <h2>Your capabilities</h2>
        <p>
          Granted by the server from your role assignment. The portal uses this to decide what
          to show; every request is re-checked server-side regardless.
        </p>
        <ul>
          {session.capabilities.map((capability) => (
            <li key={capability}>
              <code>{capability}</code>
            </li>
          ))}
        </ul>
      </div>

      <div className="card">
        <h2>Coming in later milestones</h2>
        <ul>
          <li>Review queue and application details — PR1-M6</li>
          <li>Survey assignment and survey review — PR1-M6</li>
          <li>GIS parcel map with overlap warnings — PR1-M6</li>
          <li>Approval, registration and certificate issuance — PR1-M6 to PR1-M8</li>
        </ul>
      </div>

      <p>
        <a href="/api/auth/logout">Sign out</a>
      </p>
    </>
  );
}
