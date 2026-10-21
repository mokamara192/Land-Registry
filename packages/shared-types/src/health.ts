/**
 * Health and readiness contracts for the PR1-M1 foundation.
 *
 * /health       — liveness. Answers "is the API process up?"
 * /health/ready — readiness. Answers "can the API actually serve requests?"
 *                 by probing each dependency it needs.
 */

/** Dependency check outcome. `degraded` means reachable but not fully configured. */
export type DependencyStatus = 'up' | 'down' | 'degraded' | 'skipped';

/** Overall readiness verdict, derived from the required dependency checks. */
export type ReadinessStatus = 'ready' | 'not_ready';

export interface DependencyCheck {
  /** Stable machine name, e.g. "database", "keycloak", "object_storage". */
  readonly name: string;
  readonly status: DependencyStatus;
  /** Round-trip duration of the probe in milliseconds. */
  readonly latencyMs: number | null;
  /**
   * Whether readiness depends on this check. Optional dependencies (Fabric in
   * PR1-M1) may be down without making the API not ready.
   */
  readonly required: boolean;
  /** Short, sanitised explanation. Never contains credentials or stack traces. */
  readonly detail: string | null;
}

export interface LivenessResponse {
  readonly status: 'alive';
  readonly service: string;
  readonly version: string;
  readonly environment: string;
  readonly prototype: true;
}

export interface ReadinessResponse {
  readonly status: ReadinessStatus;
  readonly service: string;
  readonly version: string;
  readonly environment: string;
  readonly prototype: true;
  readonly checkedAt: string;
  readonly totalLatencyMs: number;
  readonly checks: readonly DependencyCheck[];
}
