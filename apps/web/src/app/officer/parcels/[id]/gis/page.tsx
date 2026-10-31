import type { Route } from 'next';
import Link from 'next/link';
import { notFound } from 'next/navigation';

import { BoundaryMap, type MapLayer } from '@/components/officer/BoundaryMap';
import {
  ApiRefusal,
  OutcomeNotice,
  StatusBadge,
  formatDateTime,
  formatNumber,
} from '@/components/officer/ui';
import { PageHeader } from '@/components/workspace/PageHeader';
import { EmptyState, KeyValue, Panel } from '@/components/workspace/Panel';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requirePage } from '@/lib/auth/guard';
import { mayOpen } from '@/lib/auth/permissions';
import type { GisWorkspace } from '@/lib/cadastre/types';
import { isUuid } from '@/lib/officer/actions';

export const dynamic = 'force-dynamic';

/**
 * GIS QA workspace of one parcel (PR2-M3): the authoritative PostGIS boundary and its
 * hash, the append-only boundary and status histories, neighbours inside the caller's
 * jurisdiction, overlays (restriction shown only to restriction:view holders and labelled
 * "not enforced"; disputes unavailable until PR2-M5), resurvey cases and boundary
 * proposals (never applied). Read-only; export needs the gis:export grant.
 */
export default async function ParcelGisPage({
  params,
  searchParams,
}: {
  readonly params: Promise<{ id: string }>;
  readonly searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { id } = await params;
  if (!isUuid(id)) {
    notFound();
  }
  const page = `/officer/parcels/${id}/gis`;
  const session = await requirePage('parcelGis', page);
  const query = await searchParams;
  const result = await authenticatedFetch<GisWorkspace>(`/api/v1/parcels/${id}/gis-workspace`);
  if (!result.ok || result.data === null) {
    return (
      <>
        <PageHeader crumbs={[{ label: 'GIS workspace' }]} title="Parcel GIS workspace" />
        <ApiRefusal status={result.status} message={result.error} />
      </>
    );
  }
  const w = result.data;
  const mayCase = mayOpen(session.capabilities, 'resurveyCases');
  const mayProposal = mayOpen(session.capabilities, 'boundaryProposals');
  const layers: MapLayer[] = [
    ...w.nearby.map((n) => ({
      kind: (n.status === 'REGISTERED' ? 'parcel' : 'provisional') as MapLayer['kind'],
      label: `${n.parcelRef} (${n.relationship.toLowerCase()}, ${n.status.toLowerCase()})`,
      geometry: n.geometry,
    })),
    {
      kind: 'registered',
      label: `${w.parcelRef} authoritative boundary`,
      geometry: w.geometry,
    },
  ];

  return (
    <>
      <PageHeader
        crumbs={[{ label: 'Cadastral quality' }, { label: `${w.parcelRef} GIS workspace` }]}
        eyebrow="GIS QA workspace"
        title={w.parcelRef}
        badge={<StatusBadge status={w.status} />}
        meta={[
          `District ${w.districtCode}`,
          <>
            Ledger <StatusBadge status={w.ledgerStatus} />
          </>,
          `${formatNumber(w.areaSqm)} m² · ${formatNumber(w.perimeterM)} m`,
        ]}
        actions={
          w.exportAllowed ? (
            <a className="button button--secondary" href={`${page}/export`}>
              Export GeoJSON (audited)
            </a>
          ) : undefined
        }
      />
      <OutcomeNotice params={query} />
      <p className="notice">{w.notice}</p>

      <div className="detail-grid">
        <div className="detail-grid__main">
          <Panel title="Map" headingId="gis-map-heading">
            <BoundaryMap layers={layers} caption="Authoritative boundary and neighbours in your jurisdiction" />
          </Panel>

          <Panel
            title="Boundary history (append-only)"
            headingId="gis-boundary-history-heading"
            description={`Hash algorithm ${w.geometryHashAlgorithm}; hashes are shortened here (full value on hover and in the export); the live hash is in the integrity panel.`}
            flush
          >
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th scope="col">Version</th>
                    <th scope="col">Recorded</th>
                    <th scope="col">Area m²</th>
                    <th scope="col">Perimeter m</th>
                    <th scope="col">SHA-256</th>
                  </tr>
                </thead>
                <tbody>
                  {w.boundaryHistory.map((v) => (
                    <tr key={v.versionNo}>
                      <td className="numeric">{v.versionNo}</td>
                      <td className="numeric">{formatDateTime(v.recordedAt)}</td>
                      <td className="numeric">{formatNumber(v.areaSqm)}</td>
                      <td className="numeric">{formatNumber(v.perimeterM)}</td>
                      <td>
                        <code title={v.geometrySha256}>{v.geometrySha256.slice(0, 16)}…</code>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>

          <Panel title="Status history (append-only)" headingId="gis-status-history-heading" flush>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th scope="col">From</th>
                    <th scope="col">To</th>
                    <th scope="col">Effective / recorded</th>
                    <th scope="col">Origin</th>
                    <th scope="col">Actor</th>
                  </tr>
                </thead>
                <tbody>
                  {w.statusHistory.map((s, index) => (
                    <tr key={`${s.toStatus}-${index}`}>
                      <td>{s.fromStatus !== null ? <StatusBadge status={s.fromStatus} /> : '—'}</td>
                      <td>
                        <StatusBadge status={s.toStatus} />
                      </td>
                      <td className="numeric">
                        {s.effectiveAt !== null ? formatDateTime(s.effectiveAt) : 'Not recorded'}
                        <br />
                        <span className="muted">recorded {formatDateTime(s.recordedAt)}</span>
                      </td>
                      <td>{s.origin === 'BACKFILL_0016' ? 'Back-fill (0016)' : 'Trigger'}</td>
                      <td>
                        <code title={s.actorSubject}>{s.actorSubject.slice(0, 8)}…</code>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>

          <Panel title="Neighbours in your jurisdiction" headingId="gis-neighbours-heading" flush>
            {w.nearby.length === 0 ? (
              <EmptyState>No neighbouring parcel in your jurisdiction.</EmptyState>
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th scope="col">Parcel</th>
                      <th scope="col">Relationship</th>
                      <th scope="col">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {w.nearby.map((n) => (
                      <tr key={n.parcelId}>
                        <td>{n.parcelRef}</td>
                        <td>
                          <StatusBadge status={n.relationship} />
                        </td>
                        <td>
                          <StatusBadge status={n.status} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>
        </div>

        <div className="detail-grid__aside">
          <Panel title="Integrity" headingId="gis-integrity-heading">
            <dl className="kv kv--stack">
              <KeyValue label="Live geometry SHA-256">
                <code>{w.liveGeometrySha256}</code>
              </KeyValue>
              <KeyValue label="Measurement CRS">EPSG:{w.measurementSrid}</KeyValue>
              <KeyValue label="Overlaps (PostGIS)">
                {w.overlaps.length === 0 ? 'None' : w.overlaps.join(', ')}
              </KeyValue>
            </dl>
          </Panel>

          <Panel title="Overlays" headingId="gis-overlays-heading">
            <dl className="kv kv--stack">
              {w.restrictedOverlay !== null ? (
                <KeyValue label="Restriction">
                  {w.restrictedOverlay.active
                    ? `${w.restrictedOverlay.activeRestrictions ?? 0} active — ${w.restrictedOverlay.label}`
                    : `None recorded — ${w.restrictedOverlay.label}`}
                </KeyValue>
              ) : null}
              <KeyValue label="Dispute">{w.disputedOverlay.label}</KeyValue>
            </dl>
          </Panel>

          <Panel title="Resurvey cases" headingId="gis-cases-heading">
            {w.resurveyCases.length === 0 ? (
              <EmptyState>No resurvey case.</EmptyState>
            ) : (
              <ul className="file-list">
                {w.resurveyCases.map((c) => (
                  <li key={c.id}>
                    {mayCase ? (
                      <Link href={`/officer/resurvey-cases/${c.id}` as Route}>{c.caseRef}</Link>
                    ) : (
                      c.caseRef
                    )}{' '}
                    <StatusBadge status={c.status} />
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          <Panel title="Boundary proposals" headingId="gis-proposals-heading">
            {w.proposals.length === 0 ? (
              <EmptyState>No boundary proposal.</EmptyState>
            ) : (
              <ul className="file-list">
                {w.proposals.map((p) => (
                  <li key={p.id}>
                    {mayProposal ? (
                      <Link href={`/officer/boundary-proposals/${p.id}` as Route}>
                        {p.proposalRef}
                      </Link>
                    ) : (
                      p.proposalRef
                    )}{' '}
                    <StatusBadge status={p.status} /> <span className="muted">{p.label}</span>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </div>
      </div>
    </>
  );
}
