import type { ReactNode } from 'react';

import { WorkspaceShell } from '@/components/workspace/WorkspaceShell';
import { getLiveSession } from '@/lib/auth/access';

/**
 * Staff workspace frame for every /access page (PR2-M1). Presentation only: each
 * page keeps its own permission guard, and the API authorises every request and
 * every change against the caller's permissions and jurisdiction.
 */
export default async function AccessLayout({ children }: { readonly children: ReactNode }) {
  const session = await getLiveSession();
  return <WorkspaceShell session={session}>{children}</WorkspaceShell>;
}
