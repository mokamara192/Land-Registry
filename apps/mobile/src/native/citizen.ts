import { config } from "./config.ts";
import type { Session } from "./auth.ts";
import { SyncFailure } from "../domain/sync.ts";
import type {
  CaseDetail, CaseHistory, CaseSummary, CertificateItem,
  NotificationItem, PropertyItem, VerificationResult,
} from "../domain/citizen.ts";

type Envelope<T> = { success: true; data: T; correlationId: string };

/** Online, read/verify-only citizen transport; never touches the surveyor vault. */
export class CitizenClient {
  constructor(readonly session: Session) {}

  private async request<T>(path: string): Promise<T> {
    const token = await this.session.token();
    const response = await fetch(config.api + path, {
      signal: AbortSignal.timeout(30000),
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!response.ok) throw new SyncFailure(response.status);
    const body = (await response.json()) as Envelope<T>;
    if (body.success !== true) throw new Error("The registry response was incomplete.");
    return body.data;
  }

  private async pages<T>(path: string, cursorParam: string): Promise<T[]> {
    const items: T[] = [];
    let cursor: string | null = null;
    for (let guard = 0; guard < 50; guard++) {
      const query: string = cursor
        ? `${path}${path.includes("?") ? "&" : "?"}${cursorParam}=${encodeURIComponent(cursor)}`
        : path;
      const page: { items: T[]; hasMore: boolean; nextCursor: string | null } =
        await this.request<{ items: T[]; hasMore: boolean; nextCursor: string | null }>(query);
      items.push(...page.items);
      if (!page.hasMore) return items;
      if (page.nextCursor === null || page.nextCursor === cursor) {
        throw new Error("A registry page did not advance.");
      }
      cursor = page.nextCursor;
      if (items.length > 2000) throw new Error("Too many records; narrow the request.");
    }
    throw new Error("More records remain. Refresh to continue.");
  }

  applications(): Promise<CaseSummary[]> {
    return this.pages<CaseSummary>("/citizen/applications", "cursor");
  }

  properties(): Promise<PropertyItem[]> {
    return this.pages<PropertyItem>("/citizen/properties", "cursor");
  }

  certificates(): Promise<CertificateItem[]> {
    return this.pages<CertificateItem>("/citizen/certificates", "cursor");
  }

  notifications(): Promise<NotificationItem[]> {
    return this.pages<NotificationItem>("/citizen/notifications", "cursor");
  }

  caseDetail(caseId: string): Promise<CaseDetail> {
    return this.request<CaseDetail>(`/applications/${encodeURIComponent(caseId)}`);
  }

  /** Tracking reuses the exact approved case-history contract, newest last. */
  async caseHistory(caseId: string): Promise<CaseHistory["items"]> {
    const items: CaseHistory["items"] = [];
    let after = 0;
    for (let guard = 0; guard < 50; guard++) {
      const page: CaseHistory = await this.request(
        `/applications/${encodeURIComponent(caseId)}/history?afterVersion=${after}&limit=50`,
      );
      items.push(...page.items);
      if (!page.hasMore) return items;
      const next = Number(page.items.at(-1)?.version ?? "0");
      if (!Number.isSafeInteger(next) || next <= after) throw new Error("History page did not advance.");
      after = next;
    }
    throw new Error("More history remains. Refresh to continue.");
  }

  verify(reference: string): Promise<VerificationResult> {
    return this.request<VerificationResult>(`/citizen/verify/${encodeURIComponent(reference)}`);
  }
}
