import { authenticatedFetch } from '@/lib/auth/apiClient';
import { EVIDENCE_FILE_CODES } from '@/lib/cadastre/outcomes';
import { ACKNOWLEDGEMENTS, EVIDENCE_KINDS } from '@/lib/cadastre/types';
import { field, idempotencyKey, isUuid } from '@/lib/officer/actions';

type Outcome = { ok: true } | { ok: false; code: string };

function codeOf(status: number, code: string | null | undefined): string {
  if (status === 401) {
    return 'not_signed_in';
  }
  if (status === 0) {
    return 'api_unreachable';
  }
  const value = code ?? `http_${status}`;
  return EVIDENCE_FILE_CODES.includes(value) ? 'evidence_file_rejected' : value;
}

/**
 * Forward a field-evidence form (metadata + optional file) to one API evidence route as
 * multipart. Only the contract's fields are forwarded; the API validates the kind, the
 * file's bytes, size and type, the parent's state and the caller's permission and scope.
 */
export async function postEvidence(apiPath: string, form: FormData): Promise<Outcome> {
  const kind = field(form, 'kind');
  const description = field(form, 'description');
  const key = idempotencyKey(form);
  if (
    kind === null ||
    !(EVIDENCE_KINDS as readonly string[]).includes(kind) ||
    description === null ||
    key === null
  ) {
    return { ok: false, code: 'invalid_form' };
  }
  const body = new FormData();
  body.set('kind', kind);
  body.set('description', description);
  const role = field(form, 'partyRole');
  if (role !== null) {
    body.set('partyRole', role);
  }
  const ack = field(form, 'acknowledgement');
  if (ack !== null && (ACKNOWLEDGEMENTS as readonly string[]).includes(ack)) {
    body.set('acknowledgement', ack);
  }
  const file = form.get('file');
  if (file instanceof File && file.size > 0) {
    body.set('file', file, file.name);
  }
  const result = await authenticatedFetch<unknown>(apiPath, {
    method: 'POST',
    headers: { 'Idempotency-Key': key },
    body,
  });
  return result.ok ? { ok: true } : { ok: false, code: codeOf(result.status, result.code) };
}

/** Supersede one evidence item (reason required; never edited or deleted). */
export async function supersedeEvidence(form: FormData): Promise<Outcome> {
  const evidenceId = field(form, 'evidenceId');
  const reason = field(form, 'reason');
  if (evidenceId === null || !isUuid(evidenceId) || reason === null) {
    return { ok: false, code: 'invalid_form' };
  }
  const result = await authenticatedFetch<unknown>(
    `/api/v1/field-evidence/${evidenceId}/supersede`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ reason }),
    },
  );
  return result.ok ? { ok: true } : { ok: false, code: codeOf(result.status, result.code) };
}
