import type { ReferenceGeography } from '@/lib/access/types';

/**
 * Jurisdiction selector for scope forms (PR2-M1). Each option value is `NATIONAL` or
 * `<LEVEL>:<uuid>`; the route handler turns it into the API scope body. Offering an
 * option grants nothing: the API checks the place against the organization and the
 * caller's own jurisdiction.
 */
export function PlaceSelect({
  id,
  geography,
  districtCodes,
  allowNational,
}: {
  readonly id: string;
  readonly geography: ReferenceGeography;
  /** Limit the places to these districts; null means every district. */
  readonly districtCodes: readonly string[] | null;
  readonly allowNational: boolean;
}) {
  const inScope = (code: string) => districtCodes === null || districtCodes.includes(code);
  const districts = geography.districts.filter((d) => inScope(d.code));
  const areas = geography.areas.filter((a) => inScope(a.district_code));
  const communities = geography.communities.filter((c) => inScope(c.district_code));
  return (
    <select id={id} name="place" required defaultValue="">
      <option value="" disabled>
        Choose a jurisdiction
      </option>
      {allowNational ? (
        <optgroup label="National">
          <option value="NATIONAL">National (every district)</option>
        </optgroup>
      ) : null}
      {districts.length > 0 ? (
        <optgroup label="Districts">
          {districts.map((d) => (
            <option key={d.id} value={`DISTRICT:${d.id}`}>
              {d.code} — {d.name}
            </option>
          ))}
        </optgroup>
      ) : null}
      {areas.length > 0 ? (
        <optgroup label="Administrative areas">
          {areas.map((a) => (
            <option key={a.id} value={`ADMIN_AREA:${a.id}`}>
              {a.district_code} · {a.code} — {a.name}
            </option>
          ))}
        </optgroup>
      ) : null}
      {communities.length > 0 ? (
        <optgroup label="Communities">
          {communities.map((c) => (
            <option key={c.id} value={`COMMUNITY:${c.id}`}>
              {c.district_code} · {c.code} — {c.name}
            </option>
          ))}
        </optgroup>
      ) : null}
    </select>
  );
}

/** The reason field every administration form carries (3–500 characters, audited). */
export function ReasonField({ id, label = 'Reason (recorded in the audit trail)' }: {
  readonly id: string;
  readonly label?: string;
}) {
  return (
    <div className="form-row">
      <label htmlFor={id}>{label}</label>
      <input id={id} name="reason" required minLength={3} maxLength={500} />
    </div>
  );
}
