import { retryDelay } from "./offline.ts";
import type { Store } from "./store.ts";
import type { LocalAttachment, QueuedSurvey, Receipt } from "./types.ts";

export class SyncFailure extends Error {
  readonly status: number;
  constructor(status: number) {
    super(status === 401 || status === 403 ? "Sign in again; saved work is retained." :
      status === 409 ? "The server requires review of this submission." : "Connection interrupted. Retry keeps the same submission.");
    this.status = status;
  }
}
export interface SurveyTransport {
  receipt(operationId: string): Promise<Receipt | null>;
  upload(file: LocalAttachment, manifest: string): Promise<void>;
  submit(manifest: string, signature: string): Promise<Receipt>;
}

export async function synchronize(
  store: Store, transport: SurveyTransport, operationId: string,
  mayContinue: () => void, now: () => number = Date.now,
): Promise<void> {
  mayContinue();
  const claimed = await store.transaction(async tx => {
    const queue = await tx.get<QueuedSurvey>(`queue:${operationId}`);
    if (!queue || ["ACCEPTED", "CONFLICT"].includes(queue.state) || queue.nextAttemptAt > now()) return null;
    const next: QueuedSurvey = { ...queue, state: "UPLOADING", generation: queue.generation + 1, error: null };
    await tx.put(`queue:${operationId}`, next);
    return next;
  });
  if (!claimed) return;
  try {
    // Recover a lost ACK before retransmitting any attachment. Reauthorization happens server-side.
    let receipt = await transport.receipt(operationId);
    if (!receipt || receipt.state === "SERVER_VALIDATING") {
      for (const file of claimed.attachments) {
        mayContinue();
        await transport.upload(file, claimed.manifest);
      }
      mayContinue();
      receipt = await transport.submit(claimed.manifest, claimed.signature);
    }
    if (receipt.operationId !== operationId || receipt.surveyId !== claimed.surveyId) throw new Error("Receipt scope differs.");
    await store.transaction(async tx => {
      const current = await tx.get<QueuedSurvey>(`queue:${operationId}`);
      if (current?.generation !== claimed.generation) return;
      // Receipt and queue completion commit together. Never delete a draft, even if edited meanwhile.
      await tx.put(`receipt:${operationId}`, receipt);
      await tx.put(`queue:${operationId}`, { ...current, receipt, state: receipt.state,
        error: receipt.reason, attempts: 0, nextAttemptAt: 0 });
    });
  } catch (error) {
    await store.transaction(async tx => {
      const current = await tx.get<QueuedSurvey>(`queue:${operationId}`);
      if (current?.generation !== claimed.generation) return;
      const authorization = error instanceof SyncFailure && [401, 403].includes(error.status);
      await tx.put(`queue:${operationId}`, { ...current,
        state: authorization ? "AUTHORIZATION_REQUIRED" : "RETRY_REQUIRED",
        error: error instanceof SyncFailure ? error.message : "Synchronization paused. Saved evidence is retained.",
        attempts: current.attempts + 1, nextAttemptAt: authorization ? 0 : now() + retryDelay(current.attempts),
      });
    });
  }
}
