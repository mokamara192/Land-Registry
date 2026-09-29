import type { ClockObservation, Grant } from "./types.ts";

export class LockedWork extends Error {
  constructor(message = "Reconnect and unlock to continue. Your saved work is retained.") {
    super(message);
  }
}

/** A verified signature is checked by the native/auth adapter before calling this policy. */
export function requireOfflineAccess(
  grant: Grant,
  provisioned: ClockObservation,
  previous: ClockObservation,
  now: ClockObservation,
  binding: { principalId: string; deviceId: string; surveyId: string; assignmentVersion: string; policyVersionId: string },
): void {
  if (grant.iss !== "sl-dlrbvp-offline" || grant.aud !== "sl-dlrbvp-mobile-offline" ||
      grant.sub !== binding.principalId || grant.deviceId !== binding.deviceId ||
      grant.surveyId !== binding.surveyId || grant.assignmentVersion !== binding.assignmentVersion ||
      grant.policyVersionId !== binding.policyVersionId || grant.exp <= grant.iat ||
      grant.exp - grant.iat > 86400 || !provisioned.boot ||
      now.boot !== provisioned.boot || now.boot !== previous.boot ||
      ![now.wallMs, now.elapsedMs, provisioned.wallMs, provisioned.elapsedMs, previous.wallMs, previous.elapsedMs, grant.iat, grant.exp].every(Number.isFinite) ||
      !Number.isSafeInteger(grant.iat) || !Number.isSafeInteger(grant.exp) ||
      previous.elapsedMs < provisioned.elapsedMs ||
      now.elapsedMs < previous.elapsedMs || now.elapsedMs < provisioned.elapsedMs ||
      now.wallMs < previous.wallMs - 5000) {
    throw new LockedWork();
  }
  const trustedNow = grant.iat * 1000 + now.elapsedMs - provisioned.elapsedMs;
  if (Math.max(trustedNow, now.wallMs) >= grant.exp * 1000) throw new LockedWork();
}

export function retryDelay(attempts: number): number {
  return Math.min(60_000, 1000 * 2 ** Math.min(6, Math.max(0, attempts)));
}
