/**
 * The API error envelope. Messages are sanitised server-side: no stack traces,
 * SQL text or internal paths ever reach a client. The correlationId is the key
 * for matching a user-visible failure to a server log line and audit record.
 */
export interface ApiErrorBody {
  readonly code: string;
  readonly message: string;
  readonly correlationId: string;
  readonly details?: Readonly<Record<string, unknown>>;
}

export interface ApiErrorResponse {
  readonly error: ApiErrorBody;
}

export function isApiErrorResponse(value: unknown): value is ApiErrorResponse {
  if (typeof value !== 'object' || value === null || !('error' in value)) {
    return false;
  }
  const candidate = (value as { error: unknown }).error;
  return (
    typeof candidate === 'object' &&
    candidate !== null &&
    typeof (candidate as ApiErrorBody).code === 'string' &&
    typeof (candidate as ApiErrorBody).message === 'string'
  );
}
