import type { Route } from 'next';
import Link from 'next/link';
import { redirect } from 'next/navigation';

import { ApiRefusal, firstParam } from '@/components/officer/ui';
import { PageHeader } from '@/components/workspace/PageHeader';
import { Panel } from '@/components/workspace/Panel';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requirePage } from '@/lib/auth/guard';
import { mayOpen } from '@/lib/auth/permissions';
import type { ParcelLookup, RegisterReference } from '@/lib/register/types';

export const dynamic = 'force-dynamic';

const PARCEL_REF = /^SL-[A-Z]{2,6}-[0-9]{6}$/;

/**
 * Rights-register overview (PR2-M2): find a parcel's register by reference, and the
 * configured classifications and right types. The lookup is answered by the API inside
 * the caller's jurisdiction only; a parcel elsewhere looks exactly like "not found".
 */
export default async function RegisterOverviewPage({
  searchParams,
}: {
  readonly searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const session = await requirePage('registerOverview', '/register');
  const params = await searchParams;
  const ref = (firstParam(params, 'ref') ?? '').toUpperCase();
  let lookupError: { status: number; message: string | null } | null = null;
  if (ref !== '') {
    if (!PARCEL_REF.test(ref)) {
      lookupError = { status: 422, message: 'A parcel reference looks like SL-WAU-000123.' };
    } else if (mayOpen(session.capabilities, 'registerParcelRights')) {
      const found = await authenticatedFetch<ParcelLookup>(
        `/api/v1/land-register/parcels?ref=${encodeURIComponent(ref)}`,
      );
      if (found.ok && found.data !== null) {
        redirect(`/register/parcels/${found.data.id}` as Route);
      }
      lookupError = { status: found.status, message: found.error };
    }
  }
  const reference = await authenticatedFetch<RegisterReference>('/api/v1/land-register/reference');

  return (
    <>
      <PageHeader
        crumbs={[{ label: 'Groups and rights' }, { label: 'Rights register' }]}
        eyebrow="PR2 rights register (prototype)"
        title="Rights register"
        intro="Rights, restrictions and landholding groups recorded on synthetic parcels. PR1 ownership is mirrored here as OWNERSHIP rights; it is still registered and transferred through the PR1 workflows."
        actions={
          mayOpen(session.capabilities, 'registerGroups') ? (
            <Link className="button button--secondary" href="/register/groups">
              Landholding groups
            </Link>
          ) : undefined
        }
      />
      <p className="notice">
        <strong>PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE.</strong>{' '}
        {reference.ok && reference.data !== null ? reference.data.notice : ''}
      </p>
      {reference.ok && reference.data !== null ? (
        <p className="notice" role="note">
          <strong>Restrictions are recorded only.</strong> {reference.data.restrictionNotice}
        </p>
      ) : null}

      {mayOpen(session.capabilities, 'registerParcelRights') ? (
        <form className="toolbar filter-bar" method="get" action="/register" aria-label="Find a parcel">
          <div className="form-row">
            <label htmlFor="ref">Parcel reference</label>
            <input
              id="ref"
              name="ref"
              required
              maxLength={16}
              pattern="SL-[A-Za-z]{2,6}-[0-9]{6}"
              placeholder="SL-WAU-000123"
              defaultValue={ref}
            />
          </div>
          <div className="form-row filter-bar__submit">
            <button className="button" type="submit">
              Open the parcel register
            </button>
          </div>
        </form>
      ) : null}
      {lookupError !== null ? (
        <ApiRefusal status={lookupError.status} message={lookupError.message} />
      ) : null}

      {!reference.ok || reference.data === null ? (
        <ApiRefusal status={reference.status} message={reference.error} />
      ) : (
        <div className="detail-grid">
          <div className="detail-grid__main">
            <Panel
              title="Right types"
              headingId="right-types-heading"
              description="Configured reference data. Placeholder types record a fact only; none has a legal workflow in PR2-M2."
              flush
            >
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th scope="col">Code</th>
                      <th scope="col">Label</th>
                      <th scope="col">Category</th>
                      <th scope="col">Holder</th>
                      <th scope="col">Registered here</th>
                    </tr>
                  </thead>
                  <tbody>
                    {reference.data.rightTypes.map((t) => (
                      <tr key={t.code}>
                        <td>
                          <code>{t.code}</code>
                        </td>
                        <td>
                          {t.label}
                          {t.isPlaceholder ? <span className="muted"> (placeholder)</span> : null}
                        </td>
                        <td>{t.category}</td>
                        <td>{t.holderRule}</td>
                        <td>
                          {t.isPr1Mirror
                            ? 'No — mirrors PR1 ownership'
                            : t.isRestriction
                              ? 'As a restriction (recorded only)'
                              : 'Yes'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>
          </div>
          <div className="detail-grid__aside">
            <Panel title="Landholding classifications" headingId="classifications-heading" flush>
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th scope="col">Code</th>
                      <th scope="col">Applies to</th>
                    </tr>
                  </thead>
                  <tbody>
                    {reference.data.classifications.map((c) => (
                      <tr key={c.code}>
                        <td>
                          <code>{c.code}</code>
                          <br />
                          <span className="muted">{c.label}</span>
                        </td>
                        <td>
                          {[c.appliesToParcels ? 'parcels' : null, c.appliesToGroups ? 'groups' : null]
                            .filter(Boolean)
                            .join(', ')}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="muted">Legal meaning of every classification: LEGAL VALIDATION REQUIRED.</p>
            </Panel>
          </div>
        </div>
      )}
    </>
  );
}
