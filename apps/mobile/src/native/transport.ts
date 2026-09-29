import { ed25519 } from "@noble/curves/ed25519.js";
import { config } from "./config.ts";
import { Session } from "./auth.ts";
import { Vault, fromBase64, sha256 } from "./vault.ts";
import { observeClock } from "./clock.ts";
import { requireOfflineAccess } from "../domain/offline.ts";
import { SyncFailure } from "../domain/sync.ts";
import { applyDelta } from "../domain/delta.ts";
import type { Cursor, Delta } from "../domain/delta.ts";
import type { SurveyTransport } from "../domain/sync.ts";
import type { Assignment, ClockObservation, Grant, LocalAttachment, Receipt, SurveyManifest } from "../domain/types.ts";

type Device = { deviceId: string; keyVersion: "1" };
type SavedGrant = { token: string; publicKey: string; claims: Grant; anchor: ClockObservation; previous: ClockObservation };
const decodeUrl = (value: string) => fromBase64(value.replace(/-/g, "+").replace(/_/g, "/"));
const decoder = new TextDecoder();
function verifyGrant(token: string, key: string): Grant {
  const parts = token.split(".");
  if (parts.length !== 3) throw new Error("Offline authorization is invalid.");
  const header = JSON.parse(decoder.decode(decodeUrl(parts[0]!)));
  if (header.alg !== "EdDSA" || header.typ !== "JWT" || !ed25519.verify(decodeUrl(parts[2]!), new TextEncoder().encode(`${parts[0]}.${parts[1]}`), fromBase64(key))) {
    throw new Error("Offline authorization signature is invalid.");
  }
  return JSON.parse(decoder.decode(decodeUrl(parts[1]!))) as Grant;
}
export class FieldClient implements SurveyTransport {
  constructor(readonly session: Session, readonly vault: Vault) {}
  private async request<T>(path: string, options: RequestInit = {}): Promise<T> {
    this.vault.assertUnlocked();
    const token = await this.session.token();
    const response = await fetch(config.api + path, { ...options, signal: AbortSignal.timeout(45000),
      headers: { "Content-Type": "application/json", ...options.headers, Authorization: `Bearer ${token}` } });
    if (!response.ok) throw new SyncFailure(response.status);
    return (await response.json()).data as T;
  }
  async assignments(): Promise<Assignment[]> {
    const assignments: Assignment[] = [];
    let after: string | null = null;
    do {
      const page: { assignments: Assignment[]; nextSurveyId: string | null } = await this.request(`/field/assignments${after ? `?after=${encodeURIComponent(after)}` : ""}`);
      assignments.push(...page.assignments);
      if (page.nextSurveyId === after && after !== null) throw new Error("Assignment page did not advance.");
      after = page.nextSurveyId;
      if (assignments.length > 2000) throw new Error("Assignment capacity needs review; saved work is retained.");
    } while (after);
    await this.vault.transaction(async tx => {
      await tx.put("assignments", assignments);
      await tx.put("lastRefresh", new Date().toISOString());
    });
    return assignments;
  }
  async changes(assignment: Assignment): Promise<void> {
    const device = await this.enroll();
    for (let count = 0; count < 100; count++) {
      const saved = await this.vault.transaction(tx => tx.get<Cursor>(`cursor:${assignment.surveyId}`));
      const page = await this.request<Delta>(`/field/surveys/${assignment.surveyId}/changes`, { method: "POST",
        body: JSON.stringify({ deviceId: device.deviceId, assignmentVersion: assignment.assignmentVersion, cursor: saved?.value ?? null }) });
      await applyDelta(this.vault, assignment, saved?.value ?? null, page);
      if (!page.hasMore) return;
    }
    throw new Error("More history remains. Synchronize again to continue.");
  }
  async enroll(): Promise<Device> {
    const existing = await this.vault.transaction(tx => tx.get<Device>("device"));
    if (existing) return existing;
    const publicKey = this.vault.publicKey();
    const challenge = await this.request<{ challengeId: string; bytes: string }>("/field/devices/challenge", { method: "POST", body: JSON.stringify({ publicKey }) });
    const device = await this.request<Device>("/field/devices/enroll", { method: "POST", body: JSON.stringify({ challengeId: challenge.challengeId, publicKey, signature: await this.vault.sign(challenge.bytes) }) });
    await this.vault.transaction(tx => tx.put("device", device));
    return device;
  }
  async grant(assignment: Assignment): Promise<void> {
    const device = await this.enroll();
    // Anchor the request, not its response, so network delay cannot extend the grant.
    const anchor = observeClock();
    const result = await this.request<{ token: string; publicKey: string }>(`/field/surveys/${assignment.surveyId}/grant`, {
      method: "POST", body: JSON.stringify({ deviceId: device.deviceId, assignmentVersion: assignment.assignmentVersion }),
    });
    const claims = verifyGrant(result.token, result.publicKey);
    const now = observeClock();
    requireOfflineAccess(claims, anchor, anchor, now, { principalId: this.session.principal.id, deviceId: device.deviceId, surveyId: assignment.surveyId, assignmentVersion: assignment.assignmentVersion, policyVersionId: assignment.policyVersionId });
    await this.vault.transaction(tx => tx.put(`grant:${assignment.surveyId}`, { ...result, claims, anchor, previous: now } satisfies SavedGrant));
  }
  async receipt(operationId: string): Promise<Receipt | null> { return this.request(`/field/operations/${operationId}`); }
  async upload(file: LocalAttachment, manifestBytes: string): Promise<void> {
    const manifest = JSON.parse(manifestBytes) as SurveyManifest;
    const { encryptedPath: _, ...attachment } = file;
    const upload = await this.request<{ uploadId: string; completedLength: string; state: string }>("/field/uploads", { method: "POST", body: JSON.stringify({ ...attachment, deviceId: manifest.deviceId, surveyId: manifest.surveyId, assignmentVersion: manifest.assignmentVersion }) });
    if (upload.state === "FINALIZED") return;
    const bytes = await this.vault.readAttachment(file);
    try {
      let offset = Number(upload.completedLength);
      if (!Number.isSafeInteger(offset) || offset < 0 || offset > bytes.length) throw new Error("Upload cursor is invalid.");
      while (offset < bytes.length) {
        const chunk = bytes.slice(offset, offset + 256 * 1024);
        try {
          const status = await this.request<{ completedLength: string }>(`/field/uploads/${upload.uploadId}/chunks/${offset}`, { method: "PUT", headers: { "Content-Type": "application/octet-stream", "X-Content-SHA256": await sha256(chunk) }, body: chunk });
          if (Number(status.completedLength) !== offset + chunk.length) throw new Error("Upload acknowledgement differs.");
          offset += chunk.length;
        } finally { chunk.fill(0); }
      }
      await this.request(`/field/uploads/${upload.uploadId}/complete`, { method: "POST", body: "{}" });
    } finally { bytes.fill(0); }
  }
  async submit(manifest: string, signature: string): Promise<Receipt> {
    return this.request("/field/submissions", { method: "POST", body: JSON.stringify({ manifest, signature }) });
  }
}
export async function authorizeCapture(vault: Vault, principalId: string, assignment: Assignment): Promise<Device & { grantId: string }> {
  return vault.transaction(async tx => {
    const device = await tx.get<Device>("device");
    const saved = await tx.get<SavedGrant>(`grant:${assignment.surveyId}`);
    if (!device || !saved) throw new Error("Connect and prepare this assignment before capturing offline.");
    const claims = verifyGrant(saved.token, saved.publicKey), now = observeClock();
    requireOfflineAccess(claims, saved.anchor, saved.previous, now, { principalId, deviceId: device.deviceId,
      surveyId: assignment.surveyId, assignmentVersion: assignment.assignmentVersion, policyVersionId: assignment.policyVersionId });
    await tx.put(`grant:${assignment.surveyId}`, { ...saved, previous: now });
    return { ...device, grantId: claims.jti };
  });
}
