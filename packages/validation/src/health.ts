import { z } from 'zod';

/**
 * Runtime validation of the API health contracts.
 *
 * The web and mobile clients parse health responses through these schemas so a
 * malformed or unexpected payload surfaces as an explicit failure rather than
 * as a silently blank status panel.
 */

export const dependencyStatusSchema = z.enum(['up', 'down', 'degraded', 'skipped']);

export const dependencyCheckSchema = z.object({
  name: z.string().min(1),
  status: dependencyStatusSchema,
  latencyMs: z.number().nonnegative().nullable(),
  required: z.boolean(),
  detail: z.string().nullable(),
});

export const livenessResponseSchema = z.object({
  status: z.literal('alive'),
  service: z.string().min(1),
  version: z.string().min(1),
  environment: z.string().min(1),
  prototype: z.literal(true),
});

export const readinessResponseSchema = z.object({
  status: z.enum(['ready', 'not_ready']),
  service: z.string().min(1),
  version: z.string().min(1),
  environment: z.string().min(1),
  prototype: z.literal(true),
  checkedAt: z.string().min(1),
  totalLatencyMs: z.number().nonnegative(),
  checks: z.array(dependencyCheckSchema),
});

export type DependencyCheckInput = z.infer<typeof dependencyCheckSchema>;
export type LivenessResponseInput = z.infer<typeof livenessResponseSchema>;
export type ReadinessResponseInput = z.infer<typeof readinessResponseSchema>;
