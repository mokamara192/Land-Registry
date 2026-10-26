import { ApiRefusal, StatusBadge } from '@/components/officer/ui';
import { PageHeader } from '@/components/workspace/PageHeader';
import { Panel } from '@/components/workspace/Panel';
import type { OrganizationList } from '@/lib/access/types';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requirePage } from '@/lib/auth/guard';

export const dynamic = 'force-dynamic';

const TYPE_LABELS: Record<string, string> = {
  NATIONAL_REGISTRY: 'National registry',
  DISTRICT_LAND_OFFICE: 'District land office',
};

/**
 * Synthetic registry organizations (PR2-M1, ADR-0019). Read-only in this release:
 * organizations are seeded, not edited from the portal.
 */
export default async function OrganizationsPage() {
  await requirePage('accessOrganizations', '/access/organizations');
  const result = await authenticatedFetch<OrganizationList>('/api/v1/admin/organizations');

  return (
    <>
      <PageHeader
        crumbs={[{ label: 'Access administration' }, { label: 'Organizations' }]}
        eyebrow="Access administration"
        title="Organizations"
        intro="Every staff membership belongs to one of these synthetic organizations. A district land office can only hold jurisdiction inside its own district."
      />
      {!result.ok || result.data === null ? (
        <ApiRefusal status={result.status} message={result.error} />
      ) : (
        <Panel
          title="Registry organizations"
          headingId="organizations-heading"
          description="Seeded reference data. Editing organizations is not implemented in this release."
          flush
          footer={result.data.notice}
        >
          <div className="table-wrap">
            <table className="table">
              <caption>
                {result.data.items.length} organization{result.data.items.length === 1 ? '' : 's'}
              </caption>
              <thead>
                <tr>
                  <th scope="col">Code</th>
                  <th scope="col">Name</th>
                  <th scope="col">Type</th>
                  <th scope="col">District</th>
                  <th scope="col">Status</th>
                </tr>
              </thead>
              <tbody>
                {result.data.items.map((o) => (
                  <tr key={o.id}>
                    <td>
                      <code>{o.code}</code>
                    </td>
                    <td>{o.name}</td>
                    <td>{TYPE_LABELS[o.organizationType] ?? o.organizationType}</td>
                    <td>{o.districtCode ?? 'All (national)'}</td>
                    <td>
                      <StatusBadge status={o.isActive ? 'ACTIVE' : 'DISABLED'} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      )}
    </>
  );
}
