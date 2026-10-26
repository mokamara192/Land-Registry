import type { ReactNode } from 'react';

import { WorkspaceShell } from '@/components/workspace/WorkspaceShell';
import { getLiveSession } from '@/lib/auth/access';

/**
 * Staff workspace frame for every /compliance page (PR2-M1). Presentation only:
 * each page keeps its own permission guard, and the API filters every audit row and
 * count to the caller's jurisdiction.
 */
export default async function ComplianceLayout({ children }: { readonly children: ReactNode }) {
  const session = await getLiveSession();
  return <WorkspaceShell session={session}>{children}</WorkspaceShell>;
}
