import type { Route } from 'next';
import Link from 'next/link';
import { notFound } from 'next/navigation';

import { Icon } from '@/components/landing/Icon';
import { OwnershipTable } from '@/components/officer/OwnershipTable';
import { ApiRefusal, OutcomeNotice, StatusBadge, formatDateTime } from '@/components/officer/ui';
import { PageHeader } from '@/components/workspace/PageHeader';
import { EmptyState, KeyValue, Panel } from '@/components/workspace/Panel';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requireAnyRole } from '@/lib/auth/guard';
import type { CertificateSummary } from '@/lib/certificates/types';
import { isUuid, newIdempotencyKey } from '@/lib/officer/actions';
import { transferWarningText } from '@/lib/transfers/outcomes';
import type { TransferDetail, TransferEvent } from '@/lib/transfers/types';

export const dynamic = 'force-dynamic';

const MAX_DETAIL_LENGTH = 120;

/** Scalar history details only, as plain truncated text (React escapes it). */
function detailSummary(details: TransferEvent['details']): string {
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

function CertificateLink({ certificate }: { readonly certificate: CertificateSummary | null }) {
  if (certificate === null) {
    return <>—</>;
  }
  return (
    <>
      <Link href={`/officer/certificates/${certificate.id}` as Route}>
        {certificate.certificateNumber}
      </Link>{' '}
      <StatusBadge status={certificate.status} />
    </>
  );
}

function ActionsCard({ transfer }: { readonly transfer: TransferDetail }) {
  const actions = transfer.allowedActions;
  const action = `/officer/transfers/${transfer.id}/actions`;
  return (
    <Panel title="Actions" headingId="actions-heading" tone="accent" flush>
      {actions.length === 0 ? (
        <EmptyState>No action is available to your role for a transfer in this state.</EmptyState>
      ) : (
        <div className="action-list">
          {actions.includes('START_REVIEW') ? (
            <form className="action" method="post" action={action}>
              <h3>Start review</h3>
              <p className="muted">
                Take this request under review. Nothing changes ownership yet.
              </p>
              <input type="hidden" name="action" value="START_REVIEW" />
              <input type="hidden" name="expectedVersion" value={transfer.version} />
              <button type="submit" className="button">
                Start review
              </button>
            </form>
          ) : null}
          {actions.includes('APPROVE_TRANSFER') ? (
            <form className="action" method="post" action={action}>
              <h3>Approve transfer</h3>
              <p className="muted">
                In one database transaction: the current ownership is closed (kept in history), the
                transferee becomes the current owner of the whole share, and the current certificate
                is superseded. The ledger record and the replacement certificate follow. This is a
                prototype record, not a legal conveyance.
              </p>
              <input type="hidden" name="action" value="APPROVE_TRANSFER" />
              <input type="hidden" name="expectedVersion" value={transfer.version} />
              <input type="hidden" name="idempotencyKey" value={newIdempotencyKey()} />
              <div className="form-row">
                <label htmlFor="approval-note">
                  Approval note (optional, up to 2000 characters)
                </label>
                <textarea id="approval-note" name="approvalNote" maxLength={2000} />
              </div>
              <div className="form-row">
                <label htmlFor="approval-internal">Internal note (officers only, optional)</label>
                <textarea id="approval-internal" name="internalNote" maxLength={2000} />
              </div>
              <button type="submit" className="button">
                Approve ownership transfer
              </button>
            </form>
          ) : null}
          {actions.includes('REJECT_TRANSFER') ? (
            <form className="action action--danger" method="post" action={action}>
              <h3>Reject transfer</h3>
              <p className="muted">
                Ownership, certificates and the ledger stay unchanged. The reason is shown to the
                requesting owner.
              </p>
              <input type="hidden" name="action" value="REJECT_TRANSFER" />
              <input type="hidden" name="expectedVersion" value={transfer.version} />
              <input type="hidden" name="idempotencyKey" value={newIdempotencyKey()} />
              <div className="form-row">
                <label htmlFor="reject-reason">Reason (required, up to 2000 characters)</label>
                <textarea id="reject-reason" name="reason" required maxLength={2000} />
              </div>
              <div className="form-row">
                <label htmlFor="reject-internal">Internal note (officers only, optional)</label>
                <textarea id="reject-internal" name="internalNote" maxLength={2000} />
              </div>
              <button type="submit" className="button button--danger">
                Reject transfer
              </button>
            </form>
          ) : null}
          {actions.includes('VERIFY_TRANSFER') ? (
            <form className="action" method="post" action={action}>
              <h3>Verify</h3>
              <p className="muted">
                Rebuild the transfer from the registry database and compare it with the ledger.
              </p>
              <input type="hidden" name="action" value="VERIFY_TRANSFER" />
              <button type="submit" className="button">
                Verify transfer against the ledger
              </button>
            </form>
          ) : null}
          {actions.includes('RETRY_ANCHOR') ? (
            <form className="action" method="post" action={action}>
              <h3>Retry ledger record</h3>
              <p className="muted">The ledger is checked first; nothing is submitted twice.</p>
              <input type="hidden" name="action" value="RETRY_ANCHOR" />
              <button type="submit" className="button">
                Retry ledger submission
              </button>
            </form>
          ) : null}
          {actions.includes('ISSUE_REPLACEMENT') ? (
            <form className="action" method="post" action={action}>
              <h3>Replacement certificate</h3>
              <p className="muted">
                Issued only after the transfer and the registration verify against the ledger.
              </p>
              <input type="hidden" name="action" value="ISSUE_REPLACEMENT" />
              <button type="submit" className="button">
                Issue replacement certificate
              </button>
            </form>
          ) : null}
        </div>
      )}
    </Panel>
  );
}

/**
 * Officer / administrator workspace for one PROTOTYPE ownership transfer
 * (PR1-M9): the request snapshot, the parties, the full ownership chronology,
 * the decision, the ledger record and the certificates, and the actions the
 * SERVER allows for this role and state. Not a legally binding conveyance.
 */
export default async function TransferPage({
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
    `/officer/transfers/${id}`,
  );
  const query = await searchParams;
  const result = await authenticatedFetch<TransferDetail>(`/api/v1/officer/transfers/${id}`);
  if (!result.ok || result.data === null) {
    return (
      <>
        <PageHeader
          crumbs={[
            { label: 'Ownership transfers', href: '/officer/transfers' },
            { label: 'Transfer' },
          ]}
          title="Ownership transfer"
        />
        <OutcomeNotice params={query} />
        <ApiRefusal status={result.status} message={result.error} />
      </>
    );
  }
  const t = result.data;
  const anchor = t.anchor;

  return (
    <>
      <PageHeader
        crumbs={[
          { label: 'Ownership transfers', href: '/officer/transfers' },
          { label: t.parcelRef, href: `/officer/parcels/${t.parcelId}` },
          { label: t.transferRef },
        ]}
        eyebrow="Ownership transfer (prototype)"
        title={t.transferRef}
        badge={<StatusBadge status={t.status} />}
        meta={[
          `Parcel ${t.parcelRef}`,
          `Requested ${formatDateTime(t.requestedAt)}`,
          <>
            Ledger <StatusBadge status={t.ledgerStatus} />
          </>,
        ]}
      />
      <p className="notice">{t.notice}</p>
      <OutcomeNotice params={query} />
      {t.warnings.length > 0 ? (
        <div className="notice notice--error" role="note">
          <strong>Attention:</strong>
          <ul className="plain-list">
            {t.warnings.map((w) => (
              <li key={w}>
                {transferWarningText(w)} <code>{w}</code>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <div className="detail-grid">
        <div className="detail-grid__main">
          <div className="parties" role="group" aria-label="Parties to the transfer">
            <div className="parties__party">
              <span className="parties__role">From (current owner at request)</span>
              <span className="parties__name">{t.transferorName}</span>
            </div>
            <span className="parties__arrow" aria-hidden="true">
              <Icon name="transfer" />
            </span>
            <div className="parties__party">
              <span className="parties__role">To (transferee)</span>
              <span className="parties__name">{t.transfereeName}</span>
              <span className="muted">
                Recipient code <code>{t.transfereeRecipientCode}</code>
              </span>
            </div>
          </div>

          <Panel title="Request" headingId="request-heading">
            <dl className="kv">
              <KeyValue label="Parcel">
                <Link href={`/officer/parcels/${t.parcelId}` as Route}>{t.parcelRef}</Link> ·{' '}
                {[t.community, t.district].filter((p) => p !== null && p.length > 0).join(', ')} ·{' '}
                {t.areaSqm} m²
              </KeyValue>
              <KeyValue label="Registration ledger">
                <StatusBadge status={t.registrationLedgerStatus} />
              </KeyValue>
              <KeyValue label="From (current owner at request)">{t.transferorName}</KeyValue>
              <KeyValue label="To (transferee)">
                {t.transfereeName} · recipient code <code>{t.transfereeRecipientCode}</code>
              </KeyValue>
              <KeyValue label="Interest and share">
                {t.interestType.replaceAll('_', ' ')} · whole share {t.share}
              </KeyValue>
              <KeyValue label="Requested">
                {formatDateTime(t.requestedAt)} by <code>{t.requestedBySubject}</code>
              </KeyValue>
              <KeyValue label="Review started">
                {formatDateTime(t.reviewStartedAt)}
                {t.reviewStartedBySubject !== null ? (
                  <>
                    {' '}
                    by <code>{t.reviewStartedBySubject}</code>
                  </>
                ) : null}
              </KeyValue>
              <KeyValue label="Notes from the owner">{t.notes ?? '—'}</KeyValue>
              <KeyValue label="Ownership state (expected → new)" wide>
                <code>{t.expectedOwnershipStateRef}</code> → <code>{t.newOwnershipStateRef}</code>
                {t.currentOwnershipStateRef !== null ? (
                  <>
                    {' '}
                    · current <code>{t.currentOwnershipStateRef}</code>
                  </>
                ) : null}
              </KeyValue>
              <KeyValue label="Request snapshot SHA-256" wide>
                <code className="hash">{t.requestSha256}</code>
              </KeyValue>
              <KeyValue label="Consent and legal formalities" wide>
                Not captured by the prototype. Transferee acknowledgement, instruments, signatures,
                taxes and approvals: LEGAL VALIDATION REQUIRED.
              </KeyValue>
            </dl>
          </Panel>

          {t.decision !== null ? (
            <Panel title="Decision" headingId="decision-heading">
              <dl className="kv">
                <KeyValue label="Decision">
                  <StatusBadge status={t.decision.decision} /> on{' '}
                  {formatDateTime(t.decision.decidedAt)} by{' '}
                  <code>{t.decision.decidedBySubject}</code>
                </KeyValue>
                <KeyValue label="Effective date">{t.effectiveDate ?? '—'}</KeyValue>
                <KeyValue label="Ledger checks at decision">
                  registration {t.decision.registrationCheck ?? '—'} · previous transfer{' '}
                  {t.decision.previousTransferCheck ?? 'none'}
                </KeyValue>
                <KeyValue label="Reason / note" wide>
                  {t.decision.reason ?? '—'}
                </KeyValue>
                <KeyValue label="Internal note" wide>
                  {t.decision.internalNote ?? '—'}
                </KeyValue>
              </dl>
            </Panel>
          ) : null}

          <Panel title="Ownership" headingId="ownership-heading">
            <div className="table-wrap">
              <OwnershipTable caption="Current ownership of the parcel" rows={t.currentOwnership} />
            </div>
            <div className="table-wrap table-wrap--spaced">
              <OwnershipTable
                caption="Full ownership history (oldest first; closed interests are kept)"
                rows={t.ownershipHistory}
              />
            </div>
          </Panel>
        </div>
        <div className="detail-grid__aside">
          <ActionsCard transfer={t} />
          <Panel title="Certificates" headingId="certificates-heading">
            <dl className="kv kv--stack">
              <KeyValue label="Superseded by this transfer">
                <CertificateLink certificate={t.previousCertificate} />
              </KeyValue>
              <KeyValue label="Replacement certificate(s)">
                {t.replacementCertificates.length === 0 ? (
                  'None yet'
                ) : (
                  <ul className="plain-list">
                    {t.replacementCertificates.map((c) => (
                      <li key={c.id}>
                        <CertificateLink certificate={c} />
                      </li>
                    ))}
                  </ul>
                )}
              </KeyValue>
              <KeyValue label="Current certificate of the parcel">
                <CertificateLink certificate={t.currentCertificate} />
              </KeyValue>
            </dl>
          </Panel>

          <Panel
            title={
              <>
                Ledger integrity record <StatusBadge status={t.ledgerStatus} />
              </>
            }
            headingId="ledger-heading"
            footer="The ledger holds opaque references and SHA-256 commitments only: no names, codes or notes. Ledger unavailable is not the same as invalid."
          >
            {anchor === null ? (
              <p className="muted">
                No ledger record exists. One is created only when the transfer is approved.
              </p>
            ) : (
              <dl className="kv kv--stack">
                <KeyValue label="Ledger key">
                  <code>{anchor.anchorKey}</code> ({anchor.anchorSchema})
                </KeyValue>
                <KeyValue label="Contract">
                  <code>
                    {anchor.channel} / {anchor.chaincode} / {anchor.chaincodeFunction}
                  </code>
                </KeyValue>
                <KeyValue label="Transaction">
                  {anchor.fabricTxId !== null ? (
                    <code className="hash">{anchor.fabricTxId}</code>
                  ) : (
                    '—'
                  )}
                  {anchor.blockNumber !== null ? ` · block ${anchor.blockNumber}` : ''}
                </KeyValue>
                <KeyValue label="Confirmed">{formatDateTime(anchor.confirmedAt)}</KeyValue>
                <KeyValue label="Payload SHA-256">
                  <code className="hash">{anchor.payloadSha256}</code>
                </KeyValue>
                <KeyValue label="New ownership state SHA-256">
                  <code className="hash">{anchor.ownershipStateSha256}</code>
                </KeyValue>
                <KeyValue label="Attempts">
                  {anchor.attemptCount}
                  {anchor.lastErrorClass !== null && anchor.status !== 'ANCHORED'
                    ? ` · last error ${anchor.lastErrorClass}`
                    : ''}
                  {anchor.nextAttemptAt !== null
                    ? ` · next ${formatDateTime(anchor.nextAttemptAt)}`
                    : ''}
                </KeyValue>
              </dl>
            )}
            {t.attempts.length > 0 ? (
              <div className="table-wrap table-wrap--spaced">
                <table className="table">
                  <caption>Ledger attempts</caption>
                  <thead>
                    <tr>
                      <th scope="col">#</th>
                      <th scope="col">Operation</th>
                      <th scope="col">Outcome</th>
                      <th scope="col">Started</th>
                      <th scope="col">Transaction</th>
                      <th scope="col">Error</th>
                    </tr>
                  </thead>
                  <tbody>
                    {t.attempts.map((a) => (
                      <tr key={`${a.attemptNo}-${a.operation}-${a.startedAt}`}>
                        <td className="numeric">{a.attemptNo}</td>
                        <td>{a.operation}</td>
                        <td>{a.outcome ?? 'open'}</td>
                        <td className="numeric">{formatDateTime(a.startedAt)}</td>
                        <td>
                          {a.fabricTxId !== null ? (
                            <code className="hash">{a.fabricTxId}</code>
                          ) : (
                            '—'
                          )}
                        </td>
                        <td>{a.errorClass ?? '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : null}
          </Panel>
        </div>
      </div>

      <Panel title="Transfer history" headingId="history-heading" flush>
        {t.events.length === 0 ? (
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
                {t.events.map((e, index) => (
                  <tr key={`${e.eventType}-${e.occurredAt}-${index}`}>
                    <td>{e.eventType.replaceAll('_', ' ')}</td>
                    <td className="numeric">{formatDateTime(e.occurredAt)}</td>
                    <td>
                      <code>{e.actorSubject}</code>
                    </td>
                    <td>{detailSummary(e.details)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </>
  );
}
