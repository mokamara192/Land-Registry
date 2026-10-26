/**
 * SL-DLRBVP prototype brand mark: a generic shield framing a surveyed parcel.
 *
 * Deliberately generic artwork. It must never resemble the emblem, seal or
 * branding of the Government of Sierra Leone, the National Land Commission,
 * the Ministry of Lands or any other real authority (AGENTS.md §2.4).
 */
export function BrandMark({ size = 40 }: { readonly size?: number }) {
  return (
    <svg
      className="brand-mark"
      width={size}
      height={size}
      viewBox="0 0 48 48"
      aria-hidden="true"
      focusable="false"
    >
      <path
        d="M24 3 6 9.5v12.2C6 33.4 13.6 41.9 24 45c10.4-3.1 18-11.6 18-23.3V9.5L24 3Z"
        fill="#0b5033"
        stroke="#e6c35c"
        strokeWidth="2"
      />
      <path
        d="M14 30.5 19.5 16l9.5 3.2 5.5 9.3-8.8 5.6-11.7-3.6Z"
        fill="#e9f3ec"
        stroke="#e6c35c"
        strokeWidth="1.6"
        strokeLinejoin="round"
      />
      <circle cx="19.5" cy="16" r="1.9" fill="#e6c35c" />
      <circle cx="29" cy="19.2" r="1.9" fill="#e6c35c" />
      <circle cx="34.5" cy="28.5" r="1.9" fill="#e6c35c" />
      <circle cx="25.7" cy="34.1" r="1.9" fill="#e6c35c" />
      <circle cx="14" cy="30.5" r="1.9" fill="#e6c35c" />
    </svg>
  );
}
