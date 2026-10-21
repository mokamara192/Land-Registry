import { requireAnyRole } from '@/lib/auth/guard';
import { authenticatedFetch } from '@/lib/auth/apiClient';

export const dynamic = 'force-dynamic';

interface ScopeResponse {
  readonly area: string;
  readonly rolesPermitted: readonly string[];
  readonly availableFromMilestone: string;
  readonly note: string;
}

export default async function AdminPage() {
  const session = await requireAnyRole(['national_admin'], '/admin');
  const scope = await authenticatedFetch<ScopeResponse>('/api/v1/admin/scope');

  return (
    <>
      <h1 className="page-title">National administration</h1>
      <p className="page-intro">
        Signed in as <strong>{session.username}</strong> · national administrator
      </p>

      <div className="card">
        <h2>Server authorisation check</h2>
        {scope.ok && scope.data !== null ? (
          <p className="notice">{scope.data.note}</p>
        ) : (
          <div className="notice notice--error">
            <strong>The API refused or could not be reached.</strong> {scope.error}
          </div>
        )}
      </div>

      <div className="card">
        <h2>Coming in later milestones</h2>
        <ul>
          <li>User and role management — PR1-M6</li>
          <li>District, chiefdom and community reference data — PR1-M6</li>
          <li>Blockchain transaction browser — PR1-M7</li>
          <li>National audit view and reports — PR1-M6 onwards</li>
        </ul>
      </div>

      <p>
        <a href="/api/auth/logout">Sign out</a>
      </p>
    </>
  );
}
