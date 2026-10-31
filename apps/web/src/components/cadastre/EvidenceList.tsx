import { StatusBadge, formatDateTime } from '@/components/officer/ui';
import { EmptyState } from '@/components/workspace/Panel';
import type { FieldEvidence } from '@/lib/cadastre/types';
import { newIdempotencyKey } from '@/lib/officer/actions';

const STALE_TEXT: Record<string, string> = {
  SUPERSEDED: 'Superseded — kept on record, not to be relied on',
  EARLIER_REVISION: 'Belongs to an earlier survey revision',
  REVISION_SUPERSEDED: 'Its survey revision was replaced',
};

/**
 * Field-evidence metadata list (PR2-M3). Files are private: the download link asks the
 * API for a short-lived, audited grant. Stale items are labelled, never hidden. The
 * optional supersede form appears only where the server allows it; the API re-checks.
 */
export function EvidenceList({
  items,
  returnTo,
  supersedeAction,
}: {
  readonly items: readonly FieldEvidence[];
  readonly returnTo: string;
  readonly supersedeAction?: string | undefined;
}) {
  if (items.length === 0) {
    return <EmptyState>No field evidence is recorded.</EmptyState>;
  }
  return (
    <ul className="file-list">
      {items.map((e) => (
        <li key={e.id}>
          <span>
            <strong>{e.kind.replaceAll('_', ' ')}</strong> — {e.description}
            {e.partyRole !== null ? ` (party: ${e.partyRole})` : ''}
            {e.acknowledgement !== null ? ` · ${e.acknowledgement.replaceAll('_', ' ')}` : ''}
          </span>
          <span className="muted">
            <StatusBadge status={e.status} />{' '}
            {e.staleReason !== null ? `${STALE_TEXT[e.staleReason] ?? e.staleReason} · ` : ''}
            {e.surveyRevision !== null ? `revision ${e.surveyRevision} · ` : ''}
            recorded {formatDateTime(e.recordedAt)} by <code>{e.recordedBySubject}</code>
            {e.supersedeReason !== null ? ` · superseded: ${e.supersedeReason}` : ''}
          </span>
          {e.hasFile ? (
            <span className="muted">
              <a
                href={`/officer/field-evidence/${e.id}?from=${encodeURIComponent(returnTo)}`}
              >
                Download {e.contentType} ({e.sizeBytes} B)
              </a>{' '}
              · sha256 <code>{(e.sha256 ?? '').slice(0, 16)}…</code>
            </span>
          ) : null}
          {supersedeAction !== undefined && e.status === 'ACTIVE' ? (
            <form className="action" method="post" action={supersedeAction}>
              <input type="hidden" name="action" value="SUPERSEDE_EVIDENCE" />
              <input type="hidden" name="evidenceId" value={e.id} />
              <input type="hidden" name="idempotencyKey" value={newIdempotencyKey()} />
              <div className="form-row">
                <label htmlFor={`supersede-${e.id}`}>Supersede reason</label>
                <input id={`supersede-${e.id}`} name="reason" required maxLength={2000} />
              </div>
              <button className="button button--secondary" type="submit">
                Supersede evidence
              </button>
            </form>
          ) : null}
        </li>
      ))}
    </ul>
  );
}
