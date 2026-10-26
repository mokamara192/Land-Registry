import { redirect } from 'next/navigation';

import { requireSession } from '@/lib/auth/guard';
import { workspaceForRoles } from '@/lib/auth/roles';

export const dynamic = 'force-dynamic';

/**
 * Post-sign-in router.
 *
 * Every staff member signs in through the same flow and lands here; this page
 * forwards them to the workspace of their role. It grants nothing by itself:
 * the destination page checks the role again and the API checks every call.
 */
export default async function PortalPage() {
  const session = await requireSession('/portal');
  const workspace = workspaceForRoles(session.roles);
  if (workspace === null) {
    redirect('/not-authorised');
  }
  redirect(workspace);
}
