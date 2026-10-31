import { ACKNOWLEDGEMENTS, EVIDENCE_KINDS } from '@/lib/cadastre/types';
import { newIdempotencyKey } from '@/lib/officer/actions';

/**
 * Field-evidence form (PR2-M3): metadata plus an optional PDF / JPEG / PNG file, posted to
 * the page's action route as multipart. Parties are described by role, never by name.
 * The API validates the kind, the file's bytes, type and size, and the parent's state.
 */
export function EvidenceForm({
  action,
  idPrefix,
}: {
  readonly action: string;
  readonly idPrefix: string;
}) {
  return (
    <form className="action" method="post" action={action} encType="multipart/form-data">
      <h3>Record field evidence</h3>
      <input type="hidden" name="action" value="ADD_EVIDENCE" />
      <input type="hidden" name="idempotencyKey" value={newIdempotencyKey()} />
      <div className="form-row">
        <label htmlFor={`${idPrefix}-kind`}>Kind</label>
        <select id={`${idPrefix}-kind`} name="kind" defaultValue="BOUNDARY_MARKER">
          {EVIDENCE_KINDS.map((k) => (
            <option key={k} value={k}>
              {k.replaceAll('_', ' ')}
            </option>
          ))}
        </select>
      </div>
      <div className="form-row">
        <label htmlFor={`${idPrefix}-description`}>Description (synthetic, required)</label>
        <textarea id={`${idPrefix}-description`} name="description" required maxLength={2000} />
      </div>
      <div className="form-row">
        <label htmlFor={`${idPrefix}-role`}>Party role, never a name (optional)</label>
        <input id={`${idPrefix}-role`} name="partyRole" maxLength={120} placeholder="neighbour, north boundary" />
      </div>
      <div className="form-row">
        <label htmlFor={`${idPrefix}-ack`}>Acknowledgement (optional)</label>
        <select id={`${idPrefix}-ack`} name="acknowledgement" defaultValue="">
          <option value="">Not recorded</option>
          {ACKNOWLEDGEMENTS.map((a) => (
            <option key={a} value={a}>
              {a.replaceAll('_', ' ')}
            </option>
          ))}
        </select>
      </div>
      <div className="form-row">
        <label htmlFor={`${idPrefix}-file`}>File: PDF, JPEG or PNG (optional)</label>
        <input
          id={`${idPrefix}-file`}
          name="file"
          type="file"
          accept="application/pdf,image/jpeg,image/png"
        />
      </div>
      <p className="muted">
        Evidential weight of any item: LEGAL VALIDATION REQUIRED. Only metadata and a SHA-256
        are stored; the file stays private.
      </p>
      <button className="button button--secondary" type="submit">
        Record evidence
      </button>
    </form>
  );
}
