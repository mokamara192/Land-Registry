import { getPrototypeInfo, getReadiness } from '@/lib/api';

export const dynamic = 'force-dynamic';

const STATUS_LABELS: Record<string, string> = {
  up: 'Up',
  degraded: 'Degraded',
  down: 'Down',
  skipped: 'Not in scope yet',
};

const DEPENDENCY_LABELS: Record<string, string> = {
  database: 'PostgreSQL + PostGIS',
  keycloak: 'Keycloak (identity)',
  object_storage: 'Object storage (S3-compatible)',
  blockchain_fabric: 'Hyperledger Fabric',
};

function StatusBadge({ status }: { readonly status: string }) {
  const modifier = ['up', 'degraded', 'down', 'skipped'].includes(status) ? status : 'skipped';
  return (
    <span className={`badge badge--${modifier}`}>{STATUS_LABELS[status] ?? status}</span>
  );
}

export default async function StatusPage() {
  const [readiness, info] = await Promise.all([getReadiness(), getPrototypeInfo()]);

  return (
    <>
      <h1 className="page-title">System status</h1>
      <p className="page-intro">
        Live readiness of the development environment. Each dependency is probed for real: the
        database is queried, Keycloak&rsquo;s discovery document is fetched and object storage is
        listed. Nothing on this page is inferred from configuration alone.
      </p>

      <div className="card">
        <h2>Readiness</h2>

        {!readiness.ok ? (
          <div className="notice notice--error" role="alert">
            <strong>Cannot reach the API.</strong> {readiness.error} Start the stack with{' '}
            <code>docker compose --profile core up -d</code> and reload this page.
          </div>
        ) : (
          <>
            <div className="summary">
              <span className="summary__verdict">
                {readiness.data.status === 'ready' ? 'Ready' : 'Not ready'}
              </span>
              <StatusBadge status={readiness.data.status === 'ready' ? 'up' : 'down'} />
              <span>
                checked {new Date(readiness.data.checkedAt).toLocaleString('en-GB')} in{' '}
                {readiness.data.totalLatencyMs.toFixed(0)} ms
              </span>
            </div>

            <table className="table">
              <caption>
                A dependency marked &ldquo;required&rdquo; must be up or degraded for the API to
                report ready.
              </caption>
              <thead>
                <tr>
                  <th scope="col">Dependency</th>
                  <th scope="col">Status</th>
                  <th scope="col">Required</th>
                  <th scope="col">Latency</th>
                  <th scope="col">Detail</th>
                </tr>
              </thead>
              <tbody>
                {readiness.data.checks.map((check) => (
                  <tr key={check.name}>
                    <th scope="row">{DEPENDENCY_LABELS[check.name] ?? check.name}</th>
                    <td>
                      <StatusBadge status={check.status} />
                    </td>
                    <td>{check.required ? 'Yes' : 'No'}</td>
                    <td className="numeric">
                      {check.latencyMs === null ? '—' : `${check.latencyMs.toFixed(0)} ms`}
                    </td>
                    <td>{check.detail ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </div>

      {info.ok && (
        <div className="card">
          <h2>Prototype configuration</h2>
          <dl className="definition-list">
            <dt>Milestone</dt>
            <dd>{info.data.milestone}</dd>

            <dt>API version</dt>
            <dd>{info.data.version}</dd>

            <dt>Environment</dt>
            <dd>{info.data.environment}</dd>

            <dt>Issuing authority</dt>
            <dd>{info.data.issuingAuthority}</dd>

            <dt>Geometry storage CRS</dt>
            <dd>EPSG:{info.data.gisStorageSrid}</dd>

            <dt>Measurement CRS</dt>
            <dd>EPSG:{info.data.gisMeasurementSrid}</dd>

            <dt>Public owner name</dt>
            <dd>{info.data.publicOwnerNameDisclosure}</dd>

            <dt>Fabric enabled</dt>
            <dd>{info.data.fabricEnabled ? 'true' : 'false'}</dd>
          </dl>

          <p className="notice" style={{ marginTop: '1rem' }}>
            {info.data.gisMeasurementNote}
          </p>
        </div>
      )}
    </>
  );
}
