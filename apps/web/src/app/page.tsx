import Link from 'next/link';

export default function HomePage() {
  return (
    <>
      <h1 className="page-title">Prototype Release 1 — Foundation</h1>
      <p className="page-intro">
        This is the development foundation for the Sierra Leone Digital Land Registry &amp;
        Blockchain Verification Platform. Milestone PR1-M1 establishes the monorepo, the
        containerised development environment and health checking. Application features arrive
        in later milestones.
      </p>

      <div className="card">
        <h2>System status</h2>
        <p>
          The status page probes every service this platform depends on: PostgreSQL/PostGIS,
          Keycloak and S3-compatible object storage.
        </p>
        <p>
          <Link href="/status">Open the system status page</Link>
        </p>
      </div>

      <div className="card">
        <h2>What works at this milestone</h2>
        <ul>
          <li>Containerised PostgreSQL + PostGIS with the required SRIDs verified at startup</li>
          <li>Keycloak running and reachable (realm and roles are configured in PR1-M2)</li>
          <li>S3-compatible object storage with the prototype buckets provisioned</li>
          <li>FastAPI service with structured logging, correlation IDs and sanitised errors</li>
          <li>This Next.js portal, reaching the API server-side</li>
          <li>A React Native + TypeScript mobile starter sharing the workspace types</li>
        </ul>
      </div>

      <div className="card">
        <h2>Not yet implemented</h2>
        <ul>
          <li>
            <strong>Authentication and roles</strong> — PR1-M2. Nothing is access-controlled yet,
            which is why no business data exists in the system.
          </li>
          <li>
            <strong>Database schema and GIS validation</strong> — PR1-M3.
          </li>
          <li>
            <strong>Applications, surveys, certificates, transfers</strong> — PR1-M4 to PR1-M9.
          </li>
          <li>
            <strong>Hyperledger Fabric</strong> — PR1-M7: hash-only integrity records of
            registrations on a development network. No ledger transaction is ever simulated.
          </li>
        </ul>
      </div>

      <div className="notice">
        <strong>Legal status.</strong> This prototype does not legally register land and does not
        issue legally binding Sierra Leone land titles. Every workflow, role name and certificate
        detail is an approximation pending institutional and legal validation.
      </div>
    </>
  );
}
