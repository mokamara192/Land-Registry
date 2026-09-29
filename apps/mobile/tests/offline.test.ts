import assert from "node:assert/strict";
import { test } from "node:test";
import { requireOfflineAccess } from "../src/domain/offline.ts";
import { closeBoundary, validateDraftGeometry } from "../src/domain/geometry.ts";
import { queueSurvey, saveDraft } from "../src/domain/surveys.ts";
import { synchronize, SyncFailure } from "../src/domain/sync.ts";
import { applyDelta } from "../src/domain/delta.ts";
import type { SurveyTransport } from "../src/domain/sync.ts";
import type { Store, Transaction } from "../src/domain/store.ts";
import type { ClockObservation, Draft, Grant, QueuedSurvey, Receipt } from "../src/domain/types.ts";

// Transactional test double: committed bytes can be reopened by a new store instance.
class MemoryStore implements Store {
  bytes = "[]";
  private tail: Promise<unknown> = Promise.resolve();
  transaction<T>(work: (tx: Transaction) => Promise<T>): Promise<T> {
    const next = this.tail.then(async () => {
      const data = new Map<string, unknown>(JSON.parse(this.bytes));
      const result = await work({
        get: async <V>(key: string) => structuredClone(data.get(key) ?? null) as V | null,
        put: async <V>(key: string, value: V) => { data.set(key, structuredClone(value)); },
        list: async <V>(prefix: string) => [...data].filter(([key]) => key.startsWith(prefix)).map(([, value]) => structuredClone(value) as V),
      });
      this.bytes = JSON.stringify([...data]);
      return result;
    });
    this.tail = next.catch(() => {});
    return next;
  }
}
const binding = { principalId: "person", deviceId: "device", surveyId: "survey", assignmentVersion: "9", policyVersionId: "policy" };
const anchor: ClockObservation = { wallMs: 100_000, elapsedMs: 10_000, boot: "boot-1" };
const grant: Grant = { iss: "sl-dlrbvp-offline", aud: "sl-dlrbvp-mobile-offline", sub: binding.principalId, ...binding,
  iat: 100, exp: 200, jti: "grant" };
const draft: Draft = { surveyId: "survey", revision: 0, offlineGrantIds: ["grant"],
  assignment: { surveyId: "survey", caseId: "case", parcelId: "parcel", reference: "Synthetic survey",
    assignmentVersion: "9", policyVersionId: "policy", submittedVersionId: null, acceptedVersionId: null, state: "ASSIGNED", version: "1" },
  points: closeBoundary([[-13.2, 8.3], [-13.199, 8.3], [-13.2, 8.301]].map(([x, y], index) => ({
    id: `point-${index}`, x: String(x), y: String(y), z: null, sourceSrid: 4326, sourceCrs: "WGS 84",
    axes: "LONGITUDE_LATITUDE", unit: "degree", verticalDatum: null, accuracyM: "4.5", method: "PHONE_GNSS",
    observedAt: "2026-09-27T10:00:00Z", role: "OBSERVATION",
  })), "closure"),
  attachments: [{ fileId: "photo", sha256: "a".repeat(64), byteLength: "8", mediaType: "image/jpeg", purpose: "PHOTO", encryptedPath: "private/encrypted-photo" }],
  notes: "Boundary observations", landmarks: "", neighboringParcels: "", capturedFrom: "2026-09-27T10:00:00Z", savedAt: "2026-09-27T10:01:00Z",
};
const receipt: Receipt = { operationId: "operation", surveyId: "survey", state: "ACCEPTED", versionId: "version", serverVersionId: "version", sequence: "2", reason: null };
const saved = async () => {
  const store = new MemoryStore();
  const version = await saveDraft(store, structuredClone(draft), 0);
  await queueSurvey(store, version, binding, "operation", "2026-09-27T10:02:00Z", async bytes => "signature:" + bytes);
  return store;
};
const item = (store: Store) => store.transaction(tx => tx.get<QueuedSurvey>("queue:operation"));
const noLock = () => {};

test("delta snapshot keeps unsent work and commits cursor with scoped receipt", async () => {
  const store = await saved();
  const before = await item(store);
  const page = { cursor: "cursor-1", snapshotRequired: true, hasMore: false, sequence: "2",
    changes: [{ sequence: "2", kind: "RECEIPT", receipt }], submittedVersionId: "version", acceptedVersionId: null, state: "SUBMITTED" };
  await applyDelta(store, draft.assignment, null, page);
  assert.equal((await item(store))?.state, "ACCEPTED");
  assert.equal((await item(store))?.manifest, before?.manifest);
  assert.equal((await store.transaction(tx => tx.get<Draft>("draft:survey")))?.revision, 1);
  const committed = store.bytes;
  await assert.rejects(applyDelta(store, draft.assignment, null, page), /newer synchronization/);
  await assert.rejects(applyDelta(store, draft.assignment, "cursor-1", { ...page, cursor: "cursor-2", changes: [{ sequence: "2", kind: "RECEIPT", receipt: { ...receipt, surveyId: "other" } }] }), /scope differs/);
  assert.equal(store.bytes, committed);
});

test("temporary quarantine response remains retryable without changing signed evidence", async () => {
  const store = await saved();
  const before = await item(store);
  await synchronize(store, { receipt: async () => null, upload: async () => { throw new SyncFailure(409); }, submit: async () => receipt }, "operation", noLock, () => 1000);
  assert.equal((await item(store))?.state, "RETRY_REQUIRED");
  assert.equal((await item(store))?.manifest, before?.manifest);
});

test("offline scope, expiry, reboot, monotonic and wall-clock rollback fail closed", () => {
  requireOfflineAccess(grant, anchor, anchor, { ...anchor, elapsedMs: 20_000, wallMs: 110_000 }, binding);
  for (const now of [
    { ...anchor, boot: "boot-2" }, { ...anchor, elapsedMs: 9000 }, { ...anchor, wallMs: 80_000 },
    { ...anchor, elapsedMs: 111_000 }, { ...anchor, wallMs: 200_000 }, { ...anchor, elapsedMs: NaN },
  ]) assert.throws(() => requireOfflineAccess(grant, anchor, anchor, now, binding));
  for (const change of [{ deviceId: "other" }, { assignmentVersion: "10" }, { principalId: "other" }, { policyVersionId: "other" }]) {
    assert.throws(() => requireOfflineAccess(grant, anchor, anchor, anchor, { ...binding, ...change }));
  }
  assert.throws(() => requireOfflineAccess(grant, anchor, { ...anchor, wallMs: NaN }, anchor, binding));
});

test("signed bytes exclude local paths and remain immutable when a draft changes", async () => {
  const store = await saved();
  const before = (await item(store))!;
  assert.equal(before.manifest.includes("encryptedPath"), false);
  assert.equal(before.signature, "signature:SL-DLRBVP:SURVEY:v1\n" + before.manifest);
  await saveDraft(store, { ...draft, notes: "New observations" }, 1);
  assert.equal((await store.transaction(tx => tx.get<Draft>("draft-history:survey:1")))?.notes, "Boundary observations");
  assert.deepEqual(await item(store), before);
  await assert.rejects(saveDraft(store, draft, 1), /newer draft/);
});

test("lost server acknowledgement recovers after local restart without uploading twice", async () => {
  const store = await saved();
  let committed = false, uploads = 0;
  const transport: SurveyTransport = {
    receipt: async () => committed ? receipt : null,
    upload: async () => { uploads++; },
    submit: async () => { committed = true; throw new Error("Connection lost after commit"); },
  };
  await synchronize(store, transport, "operation", noLock, () => 1000);
  assert.equal((await item(store))?.state, "RETRY_REQUIRED");
  const reopened = new MemoryStore(); reopened.bytes = store.bytes;
  await synchronize(reopened, transport, "operation", noLock, () => 9000);
  assert.equal((await item(reopened))?.state, "ACCEPTED");
  assert.equal(uploads, 1);
  assert.deepEqual(await reopened.transaction(tx => tx.get("receipt:operation")), receipt);
  assert.equal((await item(reopened))?.attachments.length, 1);
  assert.ok(await reopened.transaction(tx => tx.get("draft:survey")));
});

test("revocation preserves work and does not upload; explicit later authorization can retry", async () => {
  const store = await saved(); let authorized = false, uploads = 0;
  const transport: SurveyTransport = {
    receipt: async () => { if (!authorized) throw new SyncFailure(403); return null; },
    upload: async () => { uploads++; }, submit: async () => receipt,
  };
  await synchronize(store, transport, "operation", noLock);
  assert.equal((await item(store))?.state, "AUTHORIZATION_REQUIRED");
  assert.equal(uploads, 0);
  authorized = true;
  await synchronize(store, transport, "operation", noLock);
  assert.equal((await item(store))?.state, "ACCEPTED");
});

test("a conflict keeps the exact signed candidate and its server version", async () => {
  const store = await saved(), before = (await item(store))!;
  await synchronize(store, { receipt: async () => null, upload: async () => {},
    submit: async () => ({ ...receipt, state: "CONFLICT", versionId: null, serverVersionId: "newer", reason: "BASE_CHANGED" }),
  }, "operation", noLock);
  const result = (await item(store))!;
  assert.equal(result.state, "CONFLICT"); assert.equal(result.manifest, before.manifest);
  assert.equal(result.receipt?.serverVersionId, "newer");
  assert.equal(result.attachments[0]?.encryptedPath, before.attachments[0]?.encryptedPath);
});

test("late worker cannot replace a newer worker's committed receipt", async () => {
  const store = await saved(); let release!: () => void, entered!: () => void;
  const enteredPromise = new Promise<void>(resolve => { entered = resolve; });
  const blocked = new Promise<void>(resolve => { release = resolve; });
  const first = synchronize(store, { receipt: async () => { entered(); await blocked; throw new Error("late failure"); },
    upload: async () => {}, submit: async () => receipt }, "operation", noLock);
  await enteredPromise;
  await synchronize(store, { receipt: async () => receipt, upload: async () => {}, submit: async () => receipt }, "operation", noLock);
  release(); await first;
  assert.equal((await item(store))?.state, "ACCEPTED");
});

test("an interrupted transaction does not acknowledge or erase queued work", async () => {
  const store = await saved(), before = store.bytes;
  await assert.rejects(store.transaction(async tx => { await tx.put("queue:operation", { state: "ACCEPTED" }); throw new Error("disk failure"); }));
  assert.equal(store.bytes, before);
});

test("boundary closure retains source observations and rejects fabricated/mixed frames", () => {
  validateDraftGeometry(draft.points);
  assert.equal(draft.points[3]?.role, "RING_CLOSURE");
  assert.equal(draft.points[3]?.method, "DERIVED_RING_CLOSURE");
  assert.throws(() => validateDraftGeometry(draft.points.slice(0, 3)));
  assert.throws(() => validateDraftGeometry(draft.points.map((point, index) => index === 1 ? { ...point, sourceSrid: 32628 } : point)));
  assert.throws(() => validateDraftGeometry(draft.points.map(point => ({ ...point, accuracyM: "-1" }))));
});
