/**
 * Small decorative line icons for the landing page. Always `aria-hidden`:
 * every icon sits next to text that carries the meaning.
 */
export type IconName =
  | 'application'
  | 'survey'
  | 'review'
  | 'ledger'
  | 'certificate'
  | 'transfer'
  | 'shield'
  | 'key'
  | 'eye'
  | 'database'
  | 'officer'
  | 'district'
  | 'national'
  | 'arrow';

const PATHS: Record<IconName, readonly string[]> = {
  application: ['M7 3h7l5 5v13H7z', 'M14 3v5h5', 'M10 13h6', 'M10 17h6'],
  survey: ['M4 18 9 5l7 3 4 8-7 4z', 'M9 5v0', 'M12 12l.01 0'],
  review: ['M4 12s3-6 8-6 8 6 8 6-3 6-8 6-8-6-8-6Z', 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z'],
  ledger: ['M4 7h6v6H4z', 'M14 11h6v6h-6z', 'M10 10h4', 'M7 13v4h7'],
  certificate: ['M5 4h14v12H5z', 'M8 8h8', 'M8 11h5', 'M10 16l-1 5 3-2 3 2-1-5'],
  transfer: ['M4 8h13l-3-3', 'M20 16H7l3 3'],
  shield: ['M12 3 5 6v6c0 4.4 3 7.6 7 9 4-1.4 7-4.6 7-9V6z', 'm9 12 2 2 4-4'],
  key: ['M14 10a4 4 0 1 0-3.9 4H11l2 2h2v2h2v2h3v-3l-5.1-5.1A4 4 0 0 0 14 10Z'],
  eye: ['M3 12s3.5-6 9-6 9 6 9 6-3.5 6-9 6-9-6-9-6Z', 'M12 14a2 2 0 1 0 0-4 2 2 0 0 0 0 4Z'],
  database: [
    'M5 6c0-1.7 3.1-3 7-3s7 1.3 7 3-3.1 3-7 3-7-1.3-7-3Z',
    'M5 6v12c0 1.7 3.1 3 7 3s7-1.3 7-3V6',
    'M5 12c0 1.7 3.1 3 7 3s7-1.3 7-3',
  ],
  officer: ['M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z', 'M4 21c0-4 3.6-7 8-7s8 3 8 7'],
  district: ['M3 20h18', 'M5 20V9l7-5 7 5v11', 'M9 20v-6h6v6'],
  national: ['M4 21h16', 'M5 10h14', 'M12 3 4 8h16z', 'M7 10v8', 'M12 10v8', 'M17 10v8'],
  arrow: ['M5 12h14', 'm13 6 6 6-6 6'],
};

export function Icon({ name, size = 24 }: { readonly name: IconName; readonly size?: number }) {
  return (
    <svg
      className="icon"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {PATHS[name].map((d) => (
        <path key={d} d={d} />
      ))}
    </svg>
  );
}
