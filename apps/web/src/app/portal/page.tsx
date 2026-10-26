import { redirect } from 'next/navigation';

import { requireLiveSession } from '@/lib/auth/guard';
import { workspaceForPermissions } from '@/lib/auth/permissions';

export const dynamic = 'force-dynamic';

/**
 * Post-sign-in router.
 *
 * Every staff member signs in through the same flow and lands here; this page
 * forwards them to the broadest workspace their CURRENT permissions open (PR2-M1:
 * permissions, not role names). It grants nothing by itself: the destination page
 * checks its permission again and the API checks every call.
 */
export default async function PortalPage() {
  const session = await requireLiveSession('/portal');
  const workspace = workspaceForPermissions(session.capabilities);
  if (workspace === null) {
    redirect('/not-authorised?reason=no_workspace');
  }
  redirect(workspace);
}
