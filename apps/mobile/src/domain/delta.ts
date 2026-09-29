import type { Store } from "./store.ts";
import type { Assignment, QueuedSurvey } from "./types.ts";

import type { components } from "../generated/field-api.d.ts";
export type Delta = components["schemas"]["Delta"];
export type Cursor = { value: string; assignmentVersion: string; policyVersionId: string };
export async function applyDelta(store: Store, assignment: Assignment, expected: string | null, page: Delta): Promise<void> {
  await store.transaction(async tx => {
    const key = `cursor:${assignment.surveyId}`, previous = await tx.get<Cursor>(key);
    if ((previous?.value ?? null) !== expected) throw new Error("A newer synchronization page is already saved.");
    if (!/^\d+$/.test(page.sequence) || page.changes.length > 100) throw new Error("Invalid synchronization page.");
    for (const change of page.changes) {
      if (!/^\d+$/.test(change.sequence) || BigInt(change.sequence) > BigInt(page.sequence)) throw new Error("Invalid change sequence.");
      if (!change.receipt) continue;
      const receipt = change.receipt;
      if (receipt.surveyId !== assignment.surveyId || receipt.sequence !== change.sequence) throw new Error("Receipt scope differs.");
      const queued = await tx.get<QueuedSurvey>(`queue:${receipt.operationId}`);
      await tx.put(`receipt:${receipt.operationId}`, receipt);
      if (queued) {
        if (queued.surveyId !== assignment.surveyId) throw new Error("Queued operation scope differs.");
        await tx.put(`queue:${receipt.operationId}`, { ...queued, generation: queued.generation + 1,
          receipt, state: receipt.state, error: receipt.reason, attempts: 0, nextAttemptAt: 0 });
      }
    }
    // A new server snapshot never overwrites a draft or removes an unsent operation.
    await tx.put(`server:${assignment.surveyId}`, page);
    await tx.put(key, { value: page.cursor, assignmentVersion: assignment.assignmentVersion, policyVersionId: assignment.policyVersionId });
  });
}
