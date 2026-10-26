import Link from 'next/link';

import { Icon, type IconName } from '@/components/landing/Icon';
import { STAFF_SIGN_IN_HREF } from '@/lib/auth/roles';

export const dynamic = 'force-dynamic';

interface Feature {
  readonly icon: IconName;
  readonly title: string;
  readonly text: string;
}

const FEATURES: readonly Feature[] = [
  {
    icon: 'application',
    title: 'Digital land applications',
    text: 'Citizens submit first-registration applications with supporting evidence. Every document is checked by type and fingerprinted on upload.',
  },
  {
    icon: 'survey',
    title: 'GIS-validated surveys',
    text: 'Surveyors capture boundaries in the field, even offline. PostGIS validates every polygon and flags overlaps with registered parcels.',
  },
  {
    icon: 'review',
    title: 'Officer review and registration',
    text: 'Land officers review cases end to end, accept or return surveys and take registration decisions with full separation of duties.',
  },
  {
    icon: 'ledger',
    title: 'Blockchain integrity records',
    text: 'Each registration, certificate and transfer is anchored on a permissioned Hyperledger Fabric network — fingerprints only, never personal data.',
  },
  {
    icon: 'certificate',
    title: 'Verifiable certificates',
    text: 'Certificates carry a QR code. Anyone can confirm a certificate is genuine, revoked or superseded, and detect a tampered PDF.',
  },
  {
    icon: 'transfer',
    title: 'Ownership transfer with history',
    text: 'Transfers close the previous ownership historically, open the new one atomically and issue a replacement certificate.',
  },
];

const STEPS: readonly { readonly title: string; readonly text: string }[] = [
  { title: 'Apply', text: 'A citizen submits an application with evidence.' },
  { title: 'Survey', text: 'An assigned surveyor captures the boundary.' },
  { title: 'Validate', text: 'PostGIS checks geometry, area and conflicts.' },
  { title: 'Register', text: 'A land officer reviews and approves.' },
  { title: 'Anchor', text: 'The record’s fingerprint is committed to the ledger.' },
  { title: 'Verify', text: 'The certificate can be checked publicly at any time.' },
];

const ROLES: readonly {
  readonly icon: IconName;
  readonly title: string;
  readonly workspace: string;
  readonly text: string;
}[] = [
  {
    icon: 'officer',
    title: 'Land officer',
    workspace: 'Officer workspace',
    text: 'Review queue, applications, surveys, parcel registration, certificates and transfer decisions.',
  },
  {
    icon: 'district',
    title: 'District administrator',
    workspace: 'Officer workspace (oversight)',
    text: 'District caseload and records with read-mostly access. Approval actions stay with land officers.',
  },
  {
    icon: 'national',
    title: 'National administrator',
    workspace: 'National administration',
    text: 'National oversight, ledger anchoring status, certificate revocation and transfer records.',
  },
];

const TRUST: readonly Feature[] = [
  {
    icon: 'key',
    title: 'Single sign-on',
    text: 'OpenID Connect with PKCE. Tokens stay on the server; the browser holds only an httpOnly session cookie.',
  },
  {
    icon: 'shield',
    title: 'Server-side authorisation',
    text: 'Every request is checked by role and capability on the server, whatever the browser shows.',
  },
  {
    icon: 'eye',
    title: 'Privacy by design',
    text: 'Public verification masks the owner’s name. The ledger holds hashes only, never personal data.',
  },
  {
    icon: 'database',
    title: 'Auditable by default',
    text: 'State changes write audit events. Registrations keep their full ownership history.',
  },
];

export default function HomePage() {
  return (
    <div className="landing">
      {/* ------------------------------------------------------------- hero */}
      <section className="hero" aria-labelledby="hero-title">
        <div className="hero__copy">
          <p className="hero__eyebrow">Prototype Release 1 · Western Area · synthetic data</p>
          <h1 id="hero-title" className="hero__title">
            Secure land records that anyone can verify.
          </h1>
          <p className="hero__lead">
            The Sierra Leone Digital Land Registry &amp; Blockchain Verification Platform brings
            land applications, field surveys, officer review, registration and certificate
            verification into one transparent, auditable digital workflow.
          </p>
          <div className="hero__actions">
            <a className="button button--lg" href={STAFF_SIGN_IN_HREF}>
              Staff sign in
              <Icon name="arrow" size={20} />
            </a>
            <Link className="button button--lg button--outline-light" href="/verify">
              Verify a certificate
            </Link>
          </div>
          <p className="hero__note">
            For land officers, district administrators and national administrators.
          </p>
        </div>

        <aside className="hero__panel" aria-labelledby="protect-title">
          <h2 id="protect-title" className="hero__panel-title">
            How every record is protected
          </h2>
          <ol className="assurance-list">
            <li>
              <span className="assurance-list__mark" aria-hidden="true">1</span>
              <span>
                <strong>Boundary validated</strong>
                <span className="assurance-list__text">PostGIS geometry and overlap checks</span>
              </span>
            </li>
            <li>
              <span className="assurance-list__mark" aria-hidden="true">2</span>
              <span>
                <strong>Officer approved</strong>
                <span className="assurance-list__text">Separation of duties, audited</span>
              </span>
            </li>
            <li>
              <span className="assurance-list__mark" aria-hidden="true">3</span>
              <span>
                <strong>Anchored on the ledger</strong>
                <span className="assurance-list__text">Hyperledger Fabric, hash only</span>
              </span>
            </li>
            <li>
              <span className="assurance-list__mark" aria-hidden="true">4</span>
              <span>
                <strong>Publicly verifiable</strong>
                <span className="assurance-list__text">QR code and PDF integrity check</span>
              </span>
            </li>
          </ol>
        </aside>
      </section>

      {/* ------------------------------------------------------------ facts */}
      <section className="facts" aria-label="Platform at a glance">
        <dl className="facts__list">
          <div className="facts__item">
            <dt>Ledger</dt>
            <dd>Hyperledger Fabric</dd>
          </div>
          <div className="facts__item">
            <dt>Geospatial</dt>
            <dd>PostGIS · EPSG:4326 / 32628</dd>
          </div>
          <div className="facts__item">
            <dt>Identity</dt>
            <dd>OpenID Connect + PKCE</dd>
          </div>
          <div className="facts__item">
            <dt>Pilot area</dt>
            <dd>Western Area Urban &amp; Rural</dd>
          </div>
        </dl>
      </section>

      {/* --------------------------------------------------------- features */}
      <section className="section" aria-labelledby="features-title">
        <div className="section__header">
          <p className="section__eyebrow">Capabilities</p>
          <h2 id="features-title" className="section__title">
            One platform for the whole land registration journey
          </h2>
          <p className="section__lead">
            Built as a single connected service: citizen and field work on mobile, registry work
            in this portal, integrity evidence on a permissioned ledger.
          </p>
        </div>
        <ul className="feature-grid">
          {FEATURES.map((f) => (
            <li key={f.title} className="feature-card">
              <span className="feature-card__icon">
                <Icon name={f.icon} />
              </span>
              <h3 className="feature-card__title">{f.title}</h3>
              <p className="feature-card__text">{f.text}</p>
            </li>
          ))}
        </ul>
      </section>

      {/* ------------------------------------------------------------ steps */}
      <section className="section section--tinted" aria-labelledby="steps-title">
        <div className="section__header">
          <p className="section__eyebrow">Workflow</p>
          <h2 id="steps-title" className="section__title">
            From application to verified certificate
          </h2>
        </div>
        <ol className="steps">
          {STEPS.map((s, index) => (
            <li key={s.title} className="steps__item">
              <span className="steps__number" aria-hidden="true">
                {index + 1}
              </span>
              <h3 className="steps__title">{s.title}</h3>
              <p className="steps__text">{s.text}</p>
            </li>
          ))}
        </ol>
      </section>

      {/* ------------------------------------------------------------ roles */}
      <section className="section" aria-labelledby="roles-title">
        <div className="section__header">
          <p className="section__eyebrow">Registry staff</p>
          <h2 id="roles-title" className="section__title">
            One secure sign-in, the right workspace for every role
          </h2>
          <p className="section__lead">
            Land officers, district administrators and national administrators all use the same
            sign-in. After authentication the portal opens the workspace that matches the
            account&rsquo;s role.
          </p>
        </div>
        <ul className="role-grid">
          {ROLES.map((r) => (
            <li key={r.title} className="role-card">
              <span className="role-card__icon">
                <Icon name={r.icon} size={28} />
              </span>
              <h3 className="role-card__title">{r.title}</h3>
              <p className="role-card__workspace">{r.workspace}</p>
              <p className="role-card__text">{r.text}</p>
            </li>
          ))}
        </ul>
        <div className="role-cta">
          <a className="button button--lg" href={STAFF_SIGN_IN_HREF}>
            Sign in to the registry portal
            <Icon name="arrow" size={20} />
          </a>
          <p className="muted">
            Citizens and surveyors use the SL-DLRBVP mobile application.
          </p>
        </div>
      </section>

      {/* ------------------------------------------------------------ trust */}
      <section className="section section--dark" aria-labelledby="trust-title">
        <div className="section__header">
          <p className="section__eyebrow section__eyebrow--light">Security &amp; integrity</p>
          <h2 id="trust-title" className="section__title">
            Designed to be trusted
          </h2>
        </div>
        <ul className="trust-grid">
          {TRUST.map((t) => (
            <li key={t.title} className="trust-card">
              <span className="trust-card__icon">
                <Icon name={t.icon} />
              </span>
              <h3 className="trust-card__title">{t.title}</h3>
              <p className="trust-card__text">{t.text}</p>
            </li>
          ))}
        </ul>
      </section>

      {/* --------------------------------------------------------- verify CTA */}
      <section className="cta-band" aria-labelledby="verify-title">
        <div>
          <h2 id="verify-title" className="cta-band__title">
            Holding a land certificate?
          </h2>
          <p className="cta-band__text">
            Scan its QR code or enter the certificate number to check whether it is valid,
            revoked or superseded. No account needed.
          </p>
        </div>
        <Link className="button button--lg button--gold" href="/verify">
          Verify a certificate
        </Link>
      </section>

      {/* -------------------------------------------------------------- legal */}
      <div className="notice landing__legal" role="note">
        <strong>Legal status.</strong> This is a prototype. It does not legally register land and
        does not issue legally binding Sierra Leone land titles. Certificates read
        &ldquo;PROTOTYPE &mdash; NOT A LEGALLY BINDING LAND TITLE&rdquo; and are issued under the
        placeholder label &ldquo;SL-DLRBVP Prototype Registry Authority&rdquo;. Every workflow,
        role name and certificate detail is an approximation pending institutional and legal
        validation (LEGAL VALIDATION REQUIRED).
      </div>
    </div>
  );
}
