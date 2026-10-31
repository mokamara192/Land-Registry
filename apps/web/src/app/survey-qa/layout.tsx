import type { ReactNode } from 'react';

import { WorkspaceShell } from '@/components/workspace/WorkspaceShell';
import { getLiveSession } from '@/lib/auth/access';

/**
 * Staff workspace frame for every /survey-qa page (PR2-M3). Presentation only: each page
 * keeps its own permission guard, and the API authorises every request against the
 * caller's QA grants, jurisdiction and separation of duties.
 */
export default async function SurveyQaLayout({ children }: { readonly children: ReactNode }) {
  const session = await getLiveSession();
  return <WorkspaceShell session={session}>{children}</WorkspaceShell>;
}
