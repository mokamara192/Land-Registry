import { validateDraftGeometry } from "./geometry.ts";
import type { Store } from "./store.ts";
import type { Draft, QueuedSurvey, SurveyManifest } from "./types.ts";

export async function saveDraft(store: Store, draft: Draft, expectedRevision: number): Promise<Draft> {
  return store.transaction(async tx => {
    const current = await tx.get<Draft>(`draft:${draft.surveyId}`);
    if ((current?.revision ?? 0) !== expectedRevision) throw new Error("A newer draft is already saved. Reopen it before editing.");
    if (current) await tx.put(`draft-history:${draft.surveyId}:${current.revision}`, current);
    const next = { ...draft, revision: expectedRevision + 1 };
    await tx.put(`draft:${draft.surveyId}`, next);
    return next;
  });
}

export async function queueSurvey(
  store: Store, draft: Draft, binding: { principalId: string; deviceId: string },
  operationId: string, signedAt: string, sign: (bytes: string) => Promise<string>,
): Promise<QueuedSurvey> {
  validateDraftGeometry(draft.points);
  if (draft.attachments.length > 20 || draft.notes.length > 4000 || draft.landmarks.length > 2000 || draft.neighboringParcels.length > 2000) {
    throw new Error("The submission exceeds the field evidence limits.");
  }
  const manifest: SurveyManifest = {
    schema: "SL-DLRBVP_SURVEY_V1", operationId, ...binding, keyVersion: "1",
    surveyId: draft.surveyId, assignmentVersion: draft.assignment.assignmentVersion,
    policyVersionId: draft.assignment.policyVersionId, baseVersionId: draft.assignment.submittedVersionId,
    offlineGrantIds: draft.offlineGrantIds,
    capturedFrom: draft.capturedFrom, capturedUntil: signedAt,
    points: draft.points,
    attachments: draft.attachments.map(({ encryptedPath: _, ...attachment }) => attachment),
    notes: draft.notes, landmarks: draft.landmarks, neighboringParcels: draft.neighboringParcels,
  };
  const bytes = JSON.stringify(manifest);
  const signature = await sign("SL-DLRBVP:SURVEY:v1\n" + bytes);
  const queued: QueuedSurvey = {
    operationId, surveyId: draft.surveyId, draftRevision: draft.revision,
    manifest: bytes, signature, attachments: draft.attachments,
    state: "QUEUED", generation: 0, attempts: 0, nextAttemptAt: 0, error: null, receipt: null,
  };
  return store.transaction(async tx => {
    const saved = await tx.get<Draft>(`draft:${draft.surveyId}`);
    if (saved?.revision !== draft.revision) throw new Error("Draft changed during signing. Save and sign the current version.");
    const prior = await tx.get<QueuedSurvey>(`queue:${operationId}`);
    if (prior) {
      if (prior.manifest !== bytes || prior.signature !== signature) throw new Error("An operation cannot be reused for different evidence.");
      return prior;
    }
    const history = await tx.list<QueuedSurvey>("queue:");
    if (history.some(q => q.surveyId === draft.surveyId && !["ACCEPTED", "CONFLICT"].includes(q.state))) {
      throw new Error("Synchronize or resolve the existing submission before queuing another.");
    }
    await tx.put(`queue:${operationId}`, queued);
    return queued;
  });
}
