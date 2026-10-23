import { operationReady, retryDelayMs, type PendingOperation } from './domain';

export type SyncFailureKind = 'NETWORK' | 'TRANSIENT' | 'AUTH' | 'FORBIDDEN' | 'VALIDATION' | 'CONFLICT';

export function classifySyncFailure(status: number): SyncFailureKind {
  if (status === 0) return 'NETWORK';
  if (status >= 500) return 'TRANSIENT';
  if (status === 401) return 'AUTH';
  if (status === 403) return 'FORBIDDEN';
  if (status === 409) return 'CONFLICT';
  return 'VALIDATION';
}

export function isRetryable(kind: SyncFailureKind): boolean {
  return kind === 'NETWORK' || kind === 'TRANSIENT';
}

export function nextRetry(operation: PendingOperation, failure: string, now: Date): PendingOperation {
  const retryCount = operation.retryCount + 1;
  return {
    ...operation,
    retryCount,
    lastFailure: failure,
    nextAttemptAt: new Date(now.getTime() + retryDelayMs(retryCount)).toISOString(),
  };
}

export function orderedReadyOperations(
  operations: readonly PendingOperation[],
  completed: ReadonlySet<string>,
  now: Date,
): readonly PendingOperation[] {
  const rank: Record<PendingOperation['type'], number> = {
    SYNC_POINTS: 1,
    UPLOAD_PHOTO: 2,
    SUBMIT_SURVEY: 3,
  };
  return [...operations]
    .filter((operation) => operationReady(operation, completed, now))
    .sort(
      (left: PendingOperation, right: PendingOperation) =>
        rank[left.type] - rank[right.type] || left.createdAt.localeCompare(right.createdAt),
    );
}
