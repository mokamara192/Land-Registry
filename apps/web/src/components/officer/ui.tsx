import { outcomeText } from '@/lib/officer/outcomes';

/** Small presentational helpers shared by the officer pages. No business rules. */

const STATUS_TONE: Record<string, string> = {
  SUBMITTED: 'badge--skipped',
  UNDER_REVIEW: 'badge--degraded',
  SURVEY_CORRECTION_REQUESTED: 'badge--degraded',
  SURVEY_ACCEPTED: 'badge--up',
  REGISTERED: 'badge--up',
  REJECTED: 'badge--down',
  SUBMITTED_FOR_REVIEW: 'badge--degraded',
  ACCEPTED: 'badge--up',
  CORRECTION_REQUESTED: 'badge--degraded',
  // PR2-M3 technical QA states (QA approval is not registry acceptance)
  QA_IN_REVIEW: 'badge--degraded',
  QA_APPROVED: 'badge--up',
  QA_RETURNED: 'badge--down',
  ASSIGNED: 'badge--skipped',
  IN_PROGRESS: 'badge--skipped',
  // PR1-M7 ledger states
  NOT_ANCHORED: 'badge--skipped',
  PENDING: 'badge--skipped',
  FAILED_RETRYABLE: 'badge--degraded',
  FAILED_PERMANENT: 'badge--down',
  ANCHORED: 'badge--up',
  // PR1-M8 certificate states
  PREPARING: 'badge--skipped',
  PENDING_ANCHOR: 'badge--degraded',
  ISSUED: 'badge--up',
  REVOKED: 'badge--down',
  SUPERSEDED: 'badge--down',
  FAILED: 'badge--down',
  // PR1-M9 transfer states (SUBMITTED, UNDER_REVIEW, REJECTED above are shared)
  APPROVED: 'badge--up',
  CANCELLED: 'badge--skipped',
  UP: 'badge--up',
  DOWN: 'badge--down',
  // PR2-M1 accounts, memberships, scopes, grants and audit outcomes
  ACTIVE: 'badge--up',
  DISABLED: 'badge--down',
  ENDED: 'badge--skipped',
  SUCCESS: 'badge--up',
  DENIED: 'badge--down',
  CONFLICT: 'badge--degraded',
  REPLAYED: 'badge--skipped',
  PRECONDITION_FAILED: 'badge--degraded',
  // PR2-M3 QA checks, legacy QA, resurvey cases, boundary proposals (never applied)
  PASS: 'badge--up',
  WARN: 'badge--degraded',
  FAIL: 'badge--down',
  RETURNED: 'badge--down',
  NOT_APPROVED: 'badge--down',
  OPEN: 'badge--degraded',
  CLOSED: 'badge--skipped',
  REQUESTED: 'badge--degraded',
  WITHDRAWN: 'badge--skipped',
  PROVISIONAL: 'badge--skipped',
  RETIRED: 'badge--skipped',
  TOUCHING: 'badge--skipped',
  OVERLAP: 'badge--down',
  NEARBY: 'badge--skipped',
};

/** Status is always spelled out in text; colour is a secondary cue only. */
export function StatusBadge({ status }: { readonly status: string }) {
  return (
    <span className={`badge ${STATUS_TONE[status] ?? 'badge--skipped'}`}>
      {status.replaceAll('_', ' ')}
    </span>
  );
}

/** An opaque actor subject, shortened for tables; the full value is in the tooltip. */
export function Subject({ value }: { readonly value: string }) {
  return <code title={value}>{value.length > 12 ? `${value.slice(0, 8)}…` : value}</code>;
}

export function formatDateTime(value: string | null): string {
  if (value === null) {
    return '—';
  }
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toISOString().replace('T', ' ').slice(0, 19) + ' UTC';
}

export function formatNumber(value: number | null | undefined, digits = 2): string {
  return value === null || value === undefined ? '—' : value.toFixed(digits);
}

type SearchParams = Record<string, string | string[] | undefined>;

export function firstParam(params: SearchParams, name: string): string | null {
  const value = params[name];
  if (Array.isArray(value)) {
    return value[0] ?? null;
  }
  return value ?? null;
}

/** Outcome of the last form POST, from a fixed vocabulary of codes (never free text). */
export function OutcomeNotice({ params }: { readonly params: SearchParams }) {
  const result = firstParam(params, 'result');
  const error = firstParam(params, 'error');
  if (error !== null) {
    return (
      <div className="notice notice--error" role="alert">
        <strong>Not completed.</strong> {outcomeText(error)} <code>{error.slice(0, 64)}</code>
      </div>
    );
  }
  if (result !== null) {
    return (
      <div className="notice notice--success" role="status">
        {outcomeText(result)}
      </div>
    );
  }
  return null;
}

export function ApiRefusal({ status, message }: { readonly status: number; readonly message: string | null }) {
  return (
    <div className="notice notice--error" role="alert">
      <strong>Could not load this record (HTTP {status}).</strong> {message ?? ''}
    </div>
  );
}
