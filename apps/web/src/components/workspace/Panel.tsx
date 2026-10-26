import type { Route } from 'next';
import Link from 'next/link';
import type { ReactNode } from 'react';

import { Icon, type IconName } from '@/components/landing/Icon';

/**
 * A titled workspace section. `headingId` names the section for assistive
 * technology; ids must be unique on the page. `flush` removes body padding so a
 * table can run edge to edge.
 */
export function Panel({
  title,
  headingId,
  description,
  actions,
  footer,
  flush = false,
  tone,
  children,
}: {
  readonly title: ReactNode;
  readonly headingId?: string;
  readonly description?: ReactNode;
  readonly actions?: ReactNode;
  readonly footer?: ReactNode;
  readonly flush?: boolean;
  readonly tone?: 'accent';
  readonly children: ReactNode;
}) {
  return (
    <section
      className={`panel${tone === 'accent' ? ' panel--accent' : ''}`}
      aria-labelledby={headingId}
    >
      <div className="panel__header">
        <div>
          <h2 className="panel__title" id={headingId}>
            {title}
          </h2>
          {description !== undefined ? <p className="panel__desc">{description}</p> : null}
        </div>
        {actions !== undefined ? <div className="panel__actions">{actions}</div> : null}
      </div>
      <div className={flush ? 'panel__body panel__body--flush' : 'panel__body'}>{children}</div>
      {footer !== undefined ? <div className="panel__footer">{footer}</div> : null}
    </section>
  );
}

/** A label/value pair inside a `<dl className="kv">`. */
export function KeyValue({
  label,
  wide = false,
  children,
}: {
  readonly label: string;
  readonly wide?: boolean;
  readonly children: ReactNode;
}) {
  return (
    <div className={wide ? 'kv__item kv__item--wide' : 'kv__item'}>
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

/** Headline number on a dashboard. Only ever shows a count returned by the API. */
export function StatTile({
  label,
  value,
  hint,
  href,
  icon,
  tone = 'neutral',
}: {
  readonly label: string;
  readonly value: number | string | null;
  readonly hint?: string;
  readonly href?: string;
  readonly icon: IconName;
  readonly tone?: 'neutral' | 'attention' | 'positive' | 'negative';
}) {
  const body = (
    <>
      <span className="stat__top">
        <span className="stat__label">{label}</span>
        <span className="stat__icon">
          <Icon name={icon} size={20} />
        </span>
      </span>
      <span className="stat__value">
        {value === null ? '—' : typeof value === 'number' ? value.toLocaleString('en-GB') : value}
      </span>
      {hint !== undefined ? <span className="stat__hint">{hint}</span> : null}
    </>
  );
  const className = `stat stat--${tone}`;
  return href !== undefined ? (
    <Link className={className} href={href as Route}>
      {body}
    </Link>
  ) : (
    <div className={className}>{body}</div>
  );
}

/** Quiet placeholder for an empty list. */
export function EmptyState({ children }: { readonly children: ReactNode }) {
  return <p className="empty-state">{children}</p>;
}
