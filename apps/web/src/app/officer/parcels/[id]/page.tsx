import type { Route } from 'next';
import Link from 'next/link';
import { notFound } from 'next/navigation';

import { ApiRefusal, StatusBadge, formatDateTime, formatNumber } from '@/components/officer/ui';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requireAnyRole } from '@/lib/auth/guard';
import { isUuid } from '@/lib/officer/actions';
import type { ParcelOwnership } from '@/lib/officer/types';

export const dynamic = 'force-dynamic';

/**
 * A registered parcel's ownership (PR1-M6). PROTOTYPE record: no certificate,
 * no QR code and no blockchain anchor exist yet (ledger status NOT_ANCHORED).
 */
export default async function ParcelOwnershipPage({
  params,
}: {
  readonly params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  if (!isUuid(id)) {
    notFound();
  }
  await requireAnyRole(['land_officer', 'district_admin', 'national_admin'], `/officer/parcels/${id}`);
  const result = await authenticatedFetch<ParcelOwnership>(`/api/v1/parcels/${id}/ownership`);
  if (!result.ok || result.data === null) {
    return (
      <>
        <p className="breadcrumbs">
          <Link href="/officer/queue">Review queue</Link> › Parcel
        </p>
        <ApiRefusal status={result.status} message={result.error} />
      </>
    );
  }
  const { parcel, interests, history, notice } = result.data;

  return (
    <>
      <p className="breadcrumbs">
        <Link href="/officer/queue">Review queue</Link>
        {parcel.registrationApplicationId !== null ? (
          <>
            {' '}
            ›{' '}
            <Link href={`/officer/applications/${parcel.registrationApplicationId}` as Route}>
              Application
            </Link>
          </>
        ) : null}{' '}
        › {parcel.parcelRef}
      </p>
      <h1 className="page-title">
        {parcel.parcelRef} <StatusBadge status={parcel.status} />
      </h1>
      <p className="notice">
        <strong>PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE.</strong> {notice}
      </p>

      <div className="card">
        <h2>Parcel</h2>
        <dl className="definition-list">
          <dt>Area / perimeter</dt>
          <dd>
            {formatNumber(parcel.areaSqm)} m² / {formatNumber(parcel.perimeterM)} m (EPSG:
            {parcel.measurementSrid})
          </dd>
          <dt>Registered</dt>
          <dd>{formatDateTime(parcel.registeredAt)}</dd>
          <dt>Ledger status</dt>
          <dd>{parcel.ledgerStatus} (no blockchain transaction exists before PR1-M7)</dd>
          <dt>Source survey</dt>
          <dd>
            {parcel.sourceSurveyId !== null ? (
              <Link href={`/officer/surveys/${parcel.sourceSurveyId}` as Route}>accepted survey</Link>
            ) : (
              '—'
            )}
          </dd>
        </dl>
      </div>

      <div className="card">
        <h2>Ownership interests</h2>
        <table className="table">
          <thead>
            <tr>
              <th scope="col">Party</th>
              <th scope="col">Interest</th>
              <th scope="col">Share</th>
              <th scope="col">From</th>
              <th scope="col">Current</th>
              <th scope="col">Source</th>
            </tr>
          </thead>
          <tbody>
            {interests.map((i) => (
              <tr key={i.id}>
                <td>
                  {i.partyName} <span className="muted">({i.partyType.toLowerCase()})</span>
                </td>
                <td>{i.interestType}</td>
                <td className="numeric">{`${i.shareNumerator}/${i.shareDenominator}`}</td>
                <td className="numeric">{i.startDate}</td>
                <td>{i.isCurrent ? 'Yes' : `No (ended ${i.endDate ?? '—'})`}</td>
                <td>{i.sourceEvent}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="card">
        <h2>Ownership history (append-only)</h2>
        <table className="table">
          <thead>
            <tr>
              <th scope="col">Recorded</th>
              <th scope="col">Event</th>
              <th scope="col">Effective</th>
              <th scope="col">By</th>
            </tr>
          </thead>
          <tbody>
            {history.map((h, index) => (
              <tr key={`${h.ownershipInterestId}-${index}`}>
                <td className="numeric">{formatDateTime(h.recordedAt)}</td>
                <td>{h.eventType}</td>
                <td className="numeric">{h.effectiveOn}</td>
                <td>
                  <code>{h.recordedBySubject}</code>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
