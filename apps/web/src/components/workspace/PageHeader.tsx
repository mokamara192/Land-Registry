import type { Route } from 'next';
import Link from 'next/link';
import type { ReactNode } from 'react';

export interface Crumb {
  readonly label: string;
  readonly href?: string;
}

/**
 * Workspace page header: breadcrumb trail, the page's single h1, an optional
 * status badge, metadata chips, an intro line and header actions.
 */
export function PageHeader({
  crumbs = [],
  eyebrow,
  title,
  badge,
  meta = [],
  intro,
  actions,
}: {
  readonly crumbs?: readonly Crumb[];
  readonly eyebrow?: string;
  readonly title: ReactNode;
  readonly badge?: ReactNode;
  readonly meta?: readonly ReactNode[];
  readonly intro?: ReactNode;
  readonly actions?: ReactNode;
}) {
  return (
    <header className="ws-header">
      {crumbs.length > 0 ? (
        <nav className="ws-crumbs" aria-label="Breadcrumb">
          <ol>
            {crumbs.map((crumb, index) => (
              <li key={`${crumb.label}-${index}`}>
                {crumb.href !== undefined ? (
                  <Link href={crumb.href as Route}>{crumb.label}</Link>
                ) : (
                  <span aria-current="page">{crumb.label}</span>
                )}
              </li>
            ))}
          </ol>
        </nav>
      ) : null}
      <div className="ws-header__row">
        <div className="ws-header__main">
          {eyebrow !== undefined ? <p className="ws-header__eyebrow">{eyebrow}</p> : null}
          <h1 className="ws-header__title">
            <span>{title}</span>
            {badge}
          </h1>
          {meta.length > 0 ? (
            <ul className="ws-header__meta">
              {meta.map((item, index) => (
                <li key={index} className="meta-chip">
                  {item}
                </li>
              ))}
            </ul>
          ) : null}
          {intro !== undefined ? <p className="ws-header__intro">{intro}</p> : null}
        </div>
        {actions !== undefined ? <div className="ws-header__actions">{actions}</div> : null}
      </div>
    </header>
  );
}
