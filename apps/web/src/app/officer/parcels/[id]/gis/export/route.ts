import { NextResponse } from 'next/server';

import { authenticatedRawFetch } from '@/lib/auth/apiClient';
import { back, isUuid, requirePortalSession } from '@/lib/officer/actions';

/**
 * Controlled GeoJSON export of a parcel workspace (PR2-M3). The API requires the
 * gis:export grant over the parcel's jurisdiction and audits every export; the portal
 * streams the API's JSON as a download and adds nothing.
 */
export async function GET(_request: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  if (!isUuid(id)) {
    return new NextResponse('Not found.', { status: 404 });
  }
  const page = `/officer/parcels/${id}/gis`;
  const signIn = await requirePortalSession(page);
  if (signIn !== null) {
    return signIn;
  }
  const upstream = await authenticatedRawFetch(`/api/v1/parcels/${id}/gis-export`, {
    headers: { Accept: 'application/json' },
  });
  if (upstream === null) {
    return back(page, { error: 'api_unreachable' });
  }
  if (!upstream.ok) {
    const payload: unknown = await upstream.json().catch(() => null);
    const code =
      typeof payload === 'object' && payload !== null && 'error' in payload
        ? (payload as { error: { code?: unknown } }).error?.code
        : null;
    return back(page, { error: typeof code === 'string' ? code : `http_${upstream.status}` });
  }
  const body = await upstream.text();
  return new NextResponse(body, {
    status: 200,
    headers: {
      'Content-Type': 'application/geo+json; charset=utf-8',
      'Content-Disposition': `attachment; filename="parcel-${id}-workspace.geojson"`,
      'Cache-Control': 'no-store',
    },
  });
}
