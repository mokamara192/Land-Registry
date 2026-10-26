import type { Route } from 'next';
import Link from 'next/link';
import { notFound } from 'next/navigation';

import { ApiRefusal, OutcomeNotice, StatusBadge, formatDateTime } from '@/components/officer/ui';
import { PageHeader } from '@/components/workspace/PageHeader';
import { EmptyState, KeyValue, Panel } from '@/components/workspace/Panel';
import { PUBLIC_ID_PATTERN } from '@/lib/api';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requireAnyRole } from '@/lib/auth/guard';
import {
  REVOCATION_REASON_CODES,
  type CertificateDetail,
  type CertificateHistoryEvent,
  type RevocationReasonCode,
} from '@/lib/certificates/types';
import { isUuid, newIdempotencyKey } from '@/lib/officer/actions';

export const dynamic = 'force-dynamic';

const PROTOTYPE_LABEL = 'PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE.';
const QR_PREFIX = 'data:image/svg+xml;base64,';
const MAX_DETAIL_LENGTH = 160;

const REASON_LABEL: Record<RevocationReasonCode, string> = {
  ISSUED_IN_ERROR: 'Issued in error',
  DATA_CORRECTION_REQUIRED: 'Data correction required',
  FRAUD_SUSPECTED: 'Fraud suspected',
  SYNTHETIC_TEST: 'Synthetic test (prototype only)',
};

function reasonLabel(code: string | null): string {
  if (code === null) {
    return '—';
  }
  return (REASON_LABEL as Record<string, string>)[code] ?? code;
}

function formatBytes(size: number | null): string {
  if (size === null) {
    return '—';
  }
  return `${size.toLocaleString('en-GB')} bytes (${(size / 1024).toFixed(1)} KiB)`;
}

/**
 * History details are free-form server data. Only scalar values are rendered,
 * as plain text and truncated; objects and arrays are omitted. React escapes
 * the text, so nothing here can inject markup.
 */
function detailSummary(details: CertificateHistoryEvent['details']): string {
  const parts: string[] = [];
  for (const [key, value] of Object.entries(details)) {
    if (typeof value === 'string') {
      const text =
        value.length > MAX_DETAIL_LENGTH ? `${value.slice(0, MAX_DETAIL_LENGTH)}…` : value;
      parts.push(`${key}: ${text}`);
    } else if (typeof value === 'number' || typeof value === 'boolean') {
      parts.push(`${key}: ${String(value)}`);
    }
  }
  return parts.length > 0 ? parts.join(' · ') : '—';
}

function prototypeNotice(notice: string): string {
  return notice.startsWith(PROTOTYPE_LABEL) ? notice.slice(PROTOTYPE_LABEL.length).trim() : notice;
}

function ActionsCard({ certificate }: { readonly certificate: CertificateDetail }) {
  const actions = certificate.allowedActions;
  const action = `/officer/certificates/${certificate.id}/actions`;
  return (
    <Panel title="Actions" headingId="actions-heading" tone="accent" flush>
      {actions.length === 0 ? (
        <EmptyState>
          No action is available to your role for a certificate in this state.
        </EmptyState>
      ) : (
        <div className="action-list">
          {actions.includes('DOWNLOAD') ? (
            <div className="action">
              <h3>Certificate file</h3>
              <p className="muted">
                The exact issued PDF. It is served only if it still matches its recorded SHA-256.
              </p>
              {/* A plain link, not next/link: prefetching would trigger an audited download. */}
              <a
                className="button button--secondary"
                href={`/officer/certificates/${certificate.id}/pdf`}
              >
                Download PDF
              </a>
            </div>
          ) : null}
          {actions.includes('VERIFY') ? (
            <form className="action" method="post" action={action}>
              <h3>Verify</h3>
              <p className="muted">
                Compare the snapshot, the stored PDF, the ledger record and the registration.
              </p>
              <input type="hidden" name="action" value="VERIFY" />
              <button type="submit" className="button">
                Verify certificate against the ledger
              </button>
            </form>
          ) : null}
          {actions.includes('RETRY_ISSUE') ? (
            <form className="action" method="post" action={action}>
              <h3>Retry issuance record</h3>
              <input type="hidden" name="action" value="RETRY_ISSUE" />
              <button type="submit" className="button">
                Retry ledger issuance record
              </button>
            </form>
          ) : null}
          {actions.includes('RETRY_REVOKE') ? (
            <form className="action" method="post" action={action}>
              <h3>Retry revocation record</h3>
              <input type="hidden" name="action" value="RETRY_REVOKE" />
              <button type="submit" className="button">
                Retry ledger revocation record
              </button>
            </form>
          ) : null}
          {actions.includes('REVOKE') ? (
            <form className="action action--danger" method="post" action={action}>
              <h3>Revoke certificate</h3>
              <p className="muted">
                Revocation takes effect immediately for public verification and is recorded on the
                ledger. It cannot be undone. The reason text stays off the ledger.
              </p>
              <input type="hidden" name="action" value="REVOKE" />
              <input type="hidden" name="idempotencyKey" value={newIdempotencyKey()} />
              <div className="form-row">
                <label htmlFor="revoke-reason-code">Revocation reason</label>
                <select id="revoke-reason-code" name="reasonCode" required defaultValue="">
                  <option value="" disabled>
                    Choose a reason
                  </option>
                  {REVOCATION_REASON_CODES.map((code) => (
                    <option key={code} value={code}>
                      {REASON_LABEL[code]}
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-row">
                <label htmlFor="revoke-reason">Explanation (required, up to 2000 characters)</label>
                <textarea id="revoke-reason" name="reason" required maxLength={2000} />
              </div>
              <button type="submit" className="button button--danger">
                Revoke this certificate
              </button>
            </form>
          ) : null}
        </div>
      )}
    </Panel>
  );
}

/**
 * Officer / administrator view of one PROTOTYPE certificate (PR1-M8): the
 * snapshot it was rendered from, its QR verification address, its ledger
 * commitments, its history, and the actions the SERVER allows for this role
 * and state (`allowedActions`). Not a legally binding title.
 */
export default async function CertificatePage({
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
  await requireAnyRole(
    ['land_officer', 'district_admin', 'national_admin'],
    `/officer/certificates/${id}`,
  );
  const query = await searchParams;
  const result = await authenticatedFetch<CertificateDetail>(`/api/v1/certificates/${id}`);
  if (!result.ok || result.data === null) {
    return (
      <>
        <PageHeader
          crumbs={[{ label: 'Workspace', href: '/portal' }, { label: 'Certificate' }]}
          title="Prototype certificate"
        />
        <OutcomeNotice params={query} />
        <ApiRefusal status={result.status} message={result.error} />
      </>
    );
  }
  const c = result.data;
  const snapshot = c.snapshot;
  const owners = snapshot.owners ?? [];
  const qrAvailable = c.qrSvgDataUri.startsWith(QR_PREFIX);
  const publicPath = PUBLIC_ID_PATTERN.test(c.publicVerificationId)
    ? `/verify/${c.publicVerificationId}`
    : null;
  const location = [snapshot.communityName, snapshot.districtName]
    .filter((part): part is string => typeof part === 'string' && part.length > 0)
    .join(', ');

  return (
    <>
      <PageHeader
        crumbs={[
          { label: 'Workspace', href: '/portal' },
          { label: c.parcelRef, href: `/officer/parcels/${c.parcelId}` },
          { label: c.certificateNumber },
        ]}
        eyebrow="Prototype certificate"
        title={c.certificateNumber}
        badge={<StatusBadge status={c.status} />}
        meta={[
          `Parcel ${c.parcelRef}`,
          `Generated ${formatDateTime(c.generatedAt)}`,
          `Template ${c.templateVersion}`,
        ]}
      />
      <p className="notice">
        <strong>{PROTOTYPE_LABEL}</strong> {prototypeNotice(c.notice)}
      </p>
      <OutcomeNotice params={query} />

      {c.status === 'REVOKED' ? (
        <div className="notice notice--error" role="note">
          <strong>This certificate was REVOKED on {formatDateTime(c.revokedAt)}.</strong> Reason:{' '}
          {reasonLabel(c.revocationReasonCode)}
          {c.revocationReasonCode !== null ? (
            <>
              {' '}
              (<code>{c.revocationReasonCode}</code>)
            </>
          ) : null}
          . {c.revocationReason ?? ''}
          {c.revokedBySubject !== null ? (
            <>
              {' '}
              Revoked by <code>{c.revokedBySubject}</code>.
            </>
          ) : null}{' '}
          Public verification reports it as REVOKED.
        </div>
      ) : null}
      {c.status === 'SUPERSEDED' ? (
        <div className="notice notice--error" role="note">
          <strong>This certificate was SUPERSEDED on {formatDateTime(c.supersededAt)}.</strong> It
          must not be relied on. Its PDF and snapshot are preserved unchanged.{' '}
          {c.supersededByCertificateId !== null ? (
            <Link href={`/officer/certificates/${c.supersededByCertificateId}` as Route}>
              Open the replacement certificate
            </Link>
          ) : (
            'The replacement certificate is not issued yet.'
          )}
        </div>
      ) : null}
      {c.transferId !== null ? (
        <div className="notice" role="note">
          Replacement certificate following ownership transfer{' '}
          <Link href={`/officer/transfers/${c.transferId}` as Route}>(open the transfer)</Link>
          {c.supersedesCertificateId !== null ? (
            <>
              {' '}
              · replaces{' '}
              <Link href={`/officer/certificates/${c.supersedesCertificateId}` as Route}>
                the superseded certificate
              </Link>
            </>
          ) : null}
          .
        </div>
      ) : null}
      {c.status === 'FAILED' ? (
        <div className="notice notice--error" role="note">
          <strong>Issuance FAILED on {formatDateTime(c.failedAt)}.</strong> Failure class:{' '}
          <code>{c.failureClass ?? 'unknown'}</code>. This certificate was never valid.
        </div>
      ) : null}

      <div className="detail-grid">
        <div className="detail-grid__main">
          <Panel title="Certificate" headingId="certificate-heading">
            <dl className="kv">
              <KeyValue label="Parcel reference">
                <Link href={`/officer/parcels/${c.parcelId}` as Route}>{c.parcelRef}</Link>
              </KeyValue>
              <KeyValue label="Owner(s) of record">
                {owners.length === 0 ? (
                  '—'
                ) : (
                  <ul className="plain-list">
                    {owners.map((o, index) => (
                      <li key={`${o.displayName ?? 'owner'}-${index}`}>
                        {o.displayName ?? '—'}
                        {o.shareNumerator !== undefined && o.shareDenominator !== undefined
                          ? ` — share ${o.shareNumerator}/${o.shareDenominator}`
                          : ''}
                        {o.interestType !== undefined ? ` (${o.interestType})` : ''}
                      </li>
                    ))}
                  </ul>
                )}
              </KeyValue>
              <KeyValue label="Location">{location.length > 0 ? location : '—'}</KeyValue>
              <KeyValue label="Area">
                {snapshot.areaSqm !== undefined ? `${snapshot.areaSqm} m²` : '—'}
                {snapshot.measurementSrid !== undefined
                  ? ` (EPSG:${snapshot.measurementSrid})`
                  : ''}
              </KeyValue>
              <KeyValue label="Registration date">{snapshot.registrationDate ?? '—'}</KeyValue>
              <KeyValue label="Certificate date (generated)">
                {formatDateTime(c.generatedAt)}
              </KeyValue>
              <KeyValue label="Issued (ledger confirmed)">{formatDateTime(c.issuedAt)}</KeyValue>
              <KeyValue label="Issuing authority">{snapshot.issuingAuthority ?? '—'}</KeyValue>
              <KeyValue label="Template version">{c.templateVersion}</KeyValue>
              <KeyValue label="PDF size">{formatBytes(c.pdfSizeBytes)}</KeyValue>
              <KeyValue label="Requested by">
                <code>{c.requestedBySubject}</code>
              </KeyValue>
              <KeyValue label="Snapshot SHA-256" wide>
                <code className="hash">{c.snapshotSha256}</code>
              </KeyValue>
              <KeyValue label="PDF SHA-256" wide>
                {c.pdfSha256 !== null ? <code className="hash">{c.pdfSha256}</code> : '—'}
              </KeyValue>
            </dl>
          </Panel>

          <Panel title="Ledger commitments" headingId="commitments-heading" flush>
            {c.commitments.length === 0 ? (
              <EmptyState>No ledger commitment has been created yet.</EmptyState>
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th scope="col">Kind</th>
                      <th scope="col">Status</th>
                      <th scope="col">Function</th>
                      <th scope="col">Transaction</th>
                      <th scope="col">Block</th>
                      <th scope="col">Confirmed</th>
                      <th scope="col">Attempts</th>
                    </tr>
                  </thead>
                  <tbody>
                    {c.commitments.map((m) => (
                      <tr key={`${m.kind}-${m.ledgerKey}`}>
                        <td>{m.kind}</td>
                        <td>
                          <StatusBadge status={m.status} />
                          {m.lastErrorClass !== null && m.status !== 'ANCHORED' ? (
                            <span className="muted"> {m.lastErrorClass}</span>
                          ) : null}
                        </td>
                        <td>
                          <code>{m.chaincodeFunction}</code>
                        </td>
                        <td>
                          {m.fabricTxId !== null ? (
                            <code className="hash">{m.fabricTxId}</code>
                          ) : (
                            '—'
                          )}
                        </td>
                        <td className="numeric">{m.blockNumber ?? '—'}</td>
                        <td className="numeric">{formatDateTime(m.confirmedAt)}</td>
                        <td className="numeric">
                          {m.attemptCount}
                          {m.nextAttemptAt !== null
                            ? ` · next ${formatDateTime(m.nextAttemptAt)}`
                            : ''}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          <Panel title="Certificate history" headingId="history-heading" flush>
            {c.history.length === 0 ? (
              <EmptyState>No history recorded.</EmptyState>
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th scope="col">Event</th>
                      <th scope="col">When</th>
                      <th scope="col">Actor</th>
                      <th scope="col">Details</th>
                    </tr>
                  </thead>
                  <tbody>
                    {c.history.map((h, index) => (
                      <tr key={`${h.eventType}-${h.occurredAt}-${index}`}>
                        <td>{h.eventType.replaceAll('_', ' ')}</td>
                        <td className="numeric">{formatDateTime(h.occurredAt)}</td>
                        <td>
                          <code>{h.actorSubject}</code>
                        </td>
                        <td>{detailSummary(h.details)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>
        </div>

        <div className="detail-grid__aside">
          <Panel title="QR code and verification" headingId="qr-heading">
            <div className="qr-block">
              {qrAvailable ? (
                // eslint-disable-next-line @next/next/no-img-element -- inline data: URI SVG from the API; next/image adds nothing
                <img
                  src={c.qrSvgDataUri}
                  alt={`QR code linking to the public verification page for certificate ${c.certificateNumber}`}
                  width={160}
                  height={160}
                />
              ) : (
                <p className="muted">The QR code image is not available.</p>
              )}
            </div>
            <dl className="kv kv--stack">
              <KeyValue label="Verification address">
                {publicPath !== null ? (
                  <Link className="break" href={publicPath as Route}>
                    {c.verificationUrl}
                  </Link>
                ) : (
                  c.verificationUrl
                )}
              </KeyValue>
            </dl>
            <p className="muted">
              The QR code encodes only this verification address (an opaque reference). It contains
              no owner name, parcel data or ledger data. Anyone scanning it sees the public,
              minimised verification page with the owner name masked.
            </p>
          </Panel>

          <ActionsCard certificate={c} />
        </div>
      </div>
    </>
  );
}
