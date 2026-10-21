import { NextResponse } from 'next/server';

/**
 * Web application's own liveness endpoint.
 *
 * Reports whether the Next.js server is running. It deliberately does NOT
 * proxy the API's readiness: the container healthcheck for the web service
 * should not fail because a downstream dependency is still starting.
 */
export async function GET() {
  return NextResponse.json({
    status: 'alive',
    service: 'sl-dlrbvp-web',
    prototype: true,
  });
}
