import type { InterestHistoryItem } from '@/lib/transfers/types';

/**
 * Ownership chronology (PR1-M9). Every interest a parcel has ever had, oldest
 * first: closed interests are kept, never rewritten. Status is spelled out in
 * text; colour is a secondary cue only. Presentational only.
 */
export function OwnershipTable({
  caption,
  rows,
}: {
  readonly caption: string;
  readonly rows: readonly InterestHistoryItem[];
}) {
  return (
    <table className="table">
      <caption>{caption}</caption>
      <thead>
        <tr>
          <th scope="col">Owner of record</th>
          <th scope="col">Interest</th>
          <th scope="col">Share</th>
          <th scope="col">From</th>
          <th scope="col">To</th>
          <th scope="col">Source</th>
          <th scope="col">Status</th>
        </tr>
      </thead>
      <tbody>
        {rows.length === 0 ? (
          <tr>
            <td colSpan={7}>No ownership interest recorded.</td>
          </tr>
        ) : (
          rows.map((r) => (
            <tr key={r.id}>
              <td>{r.partyName}</td>
              <td>{r.interestType.replaceAll('_', ' ')}</td>
              <td className="numeric">{r.share}</td>
              <td className="numeric">{r.startDate}</td>
              <td className="numeric">{r.endDate ?? '—'}</td>
              <td>
                {r.sourceEvent.replaceAll('_', ' ')}
                {r.transferRef !== null ? ` (${r.transferRef})` : ''}
              </td>
              <td>
                {r.isCurrent ? (
                  <span className="badge badge--up">CURRENT</span>
                ) : (
                  <span className="badge badge--skipped">
                    CLOSED{r.endReason !== null ? ` · ${r.endReason}` : ''}
                    {r.closedByTransferRef !== null ? ` · ${r.closedByTransferRef}` : ''}
                  </span>
                )}
              </td>
            </tr>
          ))
        )}
      </tbody>
    </table>
  );
}
