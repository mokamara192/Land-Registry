import type { ReactNode } from 'react';

import { WorkspaceShell } from '@/components/workspace/WorkspaceShell';
import { optionalSession } from '@/lib/auth/guard';

/**
 * Staff workspace frame for every /officer page. Presentation only: each page
 * keeps its own requireAnyRole guard, and the API authorises every request.
 */
export default async function OfficerLayout({ children }: { readonly children: ReactNode }) {
  const session = await optionalSession();
  return <WorkspaceShell session={session}>{children}</WorkspaceShell>;
}
