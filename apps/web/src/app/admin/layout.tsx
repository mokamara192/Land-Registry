import type { ReactNode } from 'react';

import { WorkspaceShell } from '@/components/workspace/WorkspaceShell';
import { getLiveSession } from '@/lib/auth/access';

/**
 * Staff workspace frame for every /admin page. Presentation only: each page
 * keeps its own permission guard, and the API authorises every request.
 */
export default async function AdminLayout({ children }: { readonly children: ReactNode }) {
  const session = await getLiveSession();
  return <WorkspaceShell session={session}>{children}</WorkspaceShell>;
}
