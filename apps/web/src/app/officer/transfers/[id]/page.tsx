import type { Route } from 'next';
import Link from 'next/link';
import { notFound } from 'next/navigation';

import { OwnershipTable } from '@/components/officer/OwnershipTable';
import { ApiRefusal, OutcomeNotice, StatusBadge, formatDateTime } from '@/components/officer/ui';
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
      const text = value.length > MAX_DETAIL_LENGTH ? `${value.slice(0, MAX_DETAIL_LENGTH)}…` : value;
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
    <div className="card" aria-labelledby="actions-heading">
      <h2 id="actions-heading">Actions</h2>
      {actions.length === 0 ? (
        <p className="muted">No action is available to your role for a transfer in this state.</p>
      ) : (
        <div className="action-grid">
          {actions.includes('START_REVIEW') ? (
            <form method="post" action={action}>
              <h3>Start review</h3>
              <p className="muted">Take this request under review. Nothing changes ownership yet.</p>
              <input type="hidden" name="action" value="START_REVIEW" />
              <input type="hidden" name="expectedVersion" value={transfer.version} />
              <button type="submit" className="button">
                Start review
              </button>
            </form>
          ) : null}
          {actions.includes('APPROVE_TRANSFER') ? (
            <form method="post" action={action}>
              <h3>Approve transfer</h3>
              <p className="muted">
                In one database transaction: the current ownership is closed (kept in history),
                the transferee becomes the current owner of the whole share, and the current
                certificate is superseded. The ledger record and the replacement certificate
                follow. This is a prototype record, not a legal conveyance.
              </p>
              <input type="hidden" name="action" value="APPROVE_TRANSFER" />
              <input type="hidden" name="expectedVersion" value={transfer.version} />
              <input type="hidden" name="idempotencyKey" value={newIdempotencyKey()} />
              <div className="form-row">
                <label htmlFor="approval-note">Approval note (optional, up to 2000 characters)</label>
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
            <form method="post" action={action}>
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
            <form method="post" action={action}>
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
            <form method="post" action={action}>
              <h3>Retry ledger record</h3>
              <p className="muted">The ledger is checked first; nothing is submitted twice.</p>
              <input type="hidden" name="action" value="RETRY_ANCHOR" />
              <button type="submit" className="button">
                Retry ledger submission
              </button>
            </form>
          ) : null}
          {actions.includes('ISSUE_REPLACEMENT') ? (
            <form method="post" action={action}>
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
    </div>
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
        <p className="breadcrumbs">
          <Link href="/officer/transfers">Ownership transfers</Link> › Transfer
        </p>
        <h1 className="page-title">Ownership transfer</h1>
        <OutcomeNotice params={query} />
        <ApiRefusal status={result.status} message={result.error} />
      </>
    );
  }
  const t = result.data;
  const anchor = t.anchor;

  return (
    <>
      <p className="breadcrumbs">
        <Link href="/officer/transfers">Ownership transfers</Link> ›{' '}
        <Link href={`/officer/parcels/${t.parcelId}` as Route}>{t.parcelRef}</Link> ›{' '}
        {t.transferRef}
      </p>
      <h1 className="page-title">
        {t.transferRef} <StatusBadge status={t.status} />
      </h1>
      <p className="notice">{t.notice}</p>
      <OutcomeNotice params={query} />
      {t.warnings.length > 0 ? (
        <div className="notice notice--error" role="note">
          <strong>Attention:</strong>
          <ul>
            {t.warnings.map((w) => (
              <li key={w}>
                {transferWarningText(w)} <code>{w}</code>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <div className="card" aria-labelledby="request-heading">
        <h2 id="request-heading">Request</h2>
        <dl className="definition-list">
          <dt>Parcel</dt>
          <dd>
            <Link href={`/officer/parcels/${t.parcelId}` as Route}>{t.parcelRef}</Link> ·{' '}
            {[t.community, t.district].filter((p) => p !== null && p.length > 0).join(', ')} ·{' '}
            {t.areaSqm} m² · registration ledger <StatusBadge status={t.registrationLedgerStatus} />
          </dd>
          <dt>From (current owner at request)</dt>
          <dd>{t.transferorName}</dd>
          <dt>To (transferee)</dt>
          <dd>
            {t.transfereeName} · recipient code <code>{t.transfereeRecipientCode}</code>
          </dd>
          <dt>Interest and share</dt>
          <dd>
            {t.interestType.replaceAll('_', ' ')} · whole share {t.share}
          </dd>
          <dt>Notes from the owner</dt>
          <dd>{t.notes ?? '—'}</dd>
          <dt>Requested</dt>
          <dd>
            {formatDateTime(t.requestedAt)} by <code>{t.requestedBySubject}</code>
          </dd>
          <dt>Review started</dt>
          <dd>
            {formatDateTime(t.reviewStartedAt)}
            {t.reviewStartedBySubject !== null ? (
              <>
                {' '}
                by <code>{t.reviewStartedBySubject}</code>
              </>
            ) : null}
          </dd>
          <dt>Ownership state (expected → new)</dt>
          <dd>
            <code>{t.expectedOwnershipStateRef}</code> → <code>{t.newOwnershipStateRef}</code>
            {t.currentOwnershipStateRef !== null ? (
              <>
                {' '}
                · current <code>{t.currentOwnershipStateRef}</code>
              </>
            ) : null}
          </dd>
          <dt>Request snapshot SHA-256</dt>
          <dd>
            <code className="hash">{t.requestSha256}</code>
          </dd>
          <dt>Consent and legal formalities</dt>
          <dd>
            Not captured by the prototype. Transferee acknowledgement, instruments, signatures,
            taxes and approvals: LEGAL VALIDATION REQUIRED.
          </dd>
        </dl>
      </div>

      {t.decision !== null ? (
        <div className="card" aria-labelledby="decision-heading">
          <h2 id="decision-heading">Decision</h2>
          <dl className="definition-list">
            <dt>Decision</dt>
            <dd>
              <StatusBadge status={t.decision.decision} /> on {formatDateTime(t.decision.decidedAt)}{' '}
              by <code>{t.decision.decidedBySubject}</code>
            </dd>
            <dt>Reason / note</dt>
            <dd>{t.decision.reason ?? '—'}</dd>
            <dt>Internal note</dt>
            <dd>{t.decision.internalNote ?? '—'}</dd>
            <dt>Ledger checks at decision</dt>
            <dd>
              registration {t.decision.registrationCheck ?? '—'} · previous transfer{' '}
              {t.decision.previousTransferCheck ?? 'none'}
            </dd>
            <dt>Effective date</dt>
            <dd>{t.effectiveDate ?? '—'}</dd>
          </dl>
        </div>
      ) : null}

      <div className="card" aria-labelledby="ownership-heading">
        <h2 id="ownership-heading">Ownership</h2>
        <OwnershipTable caption="Current ownership of the parcel" rows={t.currentOwnership} />
        <OwnershipTable
          caption="Full ownership history (oldest first; closed interests are kept)"
          rows={t.ownershipHistory}
        />
      </div>

      <div className="card" aria-labelledby="certificates-heading">
        <h2 id="certificates-heading">Certificates</h2>
        <dl className="definition-list">
          <dt>Superseded by this transfer</dt>
          <dd>
            <CertificateLink certificate={t.previousCertificate} />
          </dd>
          <dt>Replacement certificate(s)</dt>
          <dd>
            {t.replacementCertificates.length === 0 ? (
              'None yet'
            ) : (
              <ul>
                {t.replacementCertificates.map((c) => (
                  <li key={c.id}>
                    <CertificateLink certificate={c} />
                  </li>
                ))}
              </ul>
            )}
          </dd>
          <dt>Current certificate of the parcel</dt>
          <dd>
            <CertificateLink certificate={t.currentCertificate} />
          </dd>
        </dl>
      </div>

      <div className="card" aria-labelledby="ledger-heading">
        <h2 id="ledger-heading">
          Ledger integrity record <StatusBadge status={t.ledgerStatus} />
        </h2>
        {anchor === null ? (
          <p className="muted">
            No ledger record exists. One is created only when the transfer is approved.
          </p>
        ) : (
          <dl className="definition-list">
            <dt>Ledger key</dt>
            <dd>
              <code>{anchor.anchorKey}</code> ({anchor.anchorSchema})
            </dd>
            <dt>Contract</dt>
            <dd>
              <code>
                {anchor.channel} / {anchor.chaincode} / {anchor.chaincodeFunction}
              </code>
            </dd>
            <dt>Payload SHA-256</dt>
            <dd>
              <code className="hash">{anchor.payloadSha256}</code>
            </dd>
            <dt>New ownership state SHA-256</dt>
            <dd>
              <code className="hash">{anchor.ownershipStateSha256}</code>
            </dd>
            <dt>Transaction</dt>
            <dd>
              {anchor.fabricTxId !== null ? <code className="hash">{anchor.fabricTxId}</code> : '—'}
              {anchor.blockNumber !== null ? ` · block ${anchor.blockNumber}` : ''}
            </dd>
            <dt>Confirmed</dt>
            <dd>{formatDateTime(anchor.confirmedAt)}</dd>
            <dt>Attempts</dt>
            <dd>
              {anchor.attemptCount}
              {anchor.lastErrorClass !== null && anchor.status !== 'ANCHORED'
                ? ` · last error ${anchor.lastErrorClass}`
                : ''}
              {anchor.nextAttemptAt !== null ? ` · next ${formatDateTime(anchor.nextAttemptAt)}` : ''}
            </dd>
          </dl>
        )}
        {t.attempts.length > 0 ? (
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
                  <td>{a.fabricTxId !== null ? <code className="hash">{a.fabricTxId}</code> : '—'}</td>
                  <td>{a.errorClass ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : null}
        <p className="muted">
          The ledger holds opaque references and SHA-256 commitments only: no names, codes or
          notes. Ledger unavailable is not the same as invalid.
        </p>
      </div>

      <ActionsCard transfer={t} />

      <div className="card" aria-labelledby="history-heading">
        <h2 id="history-heading">Transfer history</h2>
        {t.events.length === 0 ? (
          <p className="muted">No history recorded.</p>
        ) : (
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
        )}
      </div>
    </>
  );
}
