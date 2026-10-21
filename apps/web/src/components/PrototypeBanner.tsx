/**
 * Unavoidable prototype notice.
 *
 * Required on every surface: this system must never be mistaken for an
 * official service that legally registers land.
 */
export function PrototypeBanner() {
  if (process.env.NEXT_PUBLIC_PROTOTYPE_BANNER === 'false') {
    return null;
  }

  return (
    <div className="prototype-banner" role="region" aria-label="Prototype notice">
      <strong>PROTOTYPE</strong>
      <span>
        Demonstration system with synthetic data. It does not legally register land and does
        not issue legally binding Sierra Leone land titles.
      </span>
    </div>
  );
}
