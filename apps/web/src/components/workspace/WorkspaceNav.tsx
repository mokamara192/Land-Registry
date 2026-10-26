'use client';

import type { Route } from 'next';
import Link from 'next/link';
import { usePathname } from 'next/navigation';

import { Icon, type IconName } from '@/components/landing/Icon';

export interface WorkspaceNavItem {
  readonly href: string;
  readonly label: string;
  readonly icon: IconName;
  /** Path prefixes that also count as "this section" (detail pages under it). */
  readonly matches?: readonly string[];
}

export interface WorkspaceNavGroup {
  readonly label: string;
  readonly items: readonly WorkspaceNavItem[];
}

function isCurrent(pathname: string, item: WorkspaceNavItem): boolean {
  if (pathname === item.href) {
    return true;
  }
  return (item.matches ?? []).some((prefix) => pathname.startsWith(prefix));
}

/**
 * Workspace side navigation. A client component only so the current section can
 * be marked with aria-current; it renders plain links and holds no state or data.
 * Which links appear is decided on the server from the session's role; every page
 * still enforces its own role guard and the API re-checks every request.
 */
export function WorkspaceNav({ groups }: { readonly groups: readonly WorkspaceNavGroup[] }) {
  const pathname = usePathname();
  return (
    <nav className="ws-nav" aria-label="Workspace">
      {groups.map((group) => (
        <div key={group.label} className="ws-nav__group">
          <p className="ws-nav__group-label">{group.label}</p>
          <ul className="ws-nav__list">
            {group.items.map((item) => {
              const current = isCurrent(pathname, item);
              return (
                <li key={item.href}>
                  <Link
                    href={item.href as Route}
                    className="ws-nav__link"
                    aria-current={current ? 'page' : undefined}
                  >
                    <Icon name={item.icon} size={18} />
                    <span>{item.label}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}
