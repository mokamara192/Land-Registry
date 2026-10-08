import type { components } from "../generated/citizen-api.d.ts";

/** Citizen projections are read-only; received-for-review is never a legal status. */
export type CaseSummary = components["schemas"]["Summary"];
export type ApplicationsPage = components["schemas"]["CasePage"];
export type CaseDetail = components["schemas"]["Detail"];
export type CaseHistory = components["schemas"]["HistoryPage"];
export type PropertyItem = components["schemas"]["Property"];
export type PropertiesPage = components["schemas"]["PropertyPage"];
export type CertificateItem = components["schemas"]["Certificate"];
export type CertificatesPage = components["schemas"]["CertificatePage"];
export type NotificationItem = components["schemas"]["Notification"];
export type NotificationsPage = components["schemas"]["NotificationPage"];
export type VerificationResult = components["schemas"]["VerificationResult"];

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/**
 * A QR payload is only a lookup handle: either the bare verification reference or a
 * URL whose final path segment is `/v/{reference}`. Nothing else is trusted or decoded.
 */
export function parseVerificationReference(raw: string): string {
  const text = raw.trim();
  if (UUID.test(text)) return text.toLowerCase();
  let url: URL | null = null;
  try { url = new URL(text); } catch { url = null; }
  if (url) {
    if (url.protocol !== "https:" && url.protocol !== "http:") throw new Error("This QR code is not a registry verification code.");
    const match = /\/v\/([^/]+)$/.exec(url.pathname);
    if (match && UUID.test(match[1] ?? "")) return (match[1] as string).toLowerCase();
  }
  throw new Error("This QR code is not a registry verification code.");
}

const caseStateLabels: Record<string, string> = {
  DRAFT: "Draft", SUBMITTED: "Submitted", UNDER_REVIEW: "Under review",
  SURVEY_REQUIRED: "Survey required", SURVEY_COMPLETED: "Survey completed",
  DOCUMENT_VERIFICATION: "Checking documents", PUBLIC_NOTICE: "Public notice",
  OBJECTION_RECEIVED: "Objection received", CORRECTION_REQUIRED: "Correction required",
  AWAITING_APPROVAL: "Awaiting approval", APPROVED: "Approved", REGISTERED: "Registered",
  REJECTED: "Rejected", CANCELLED: "Cancelled", SUSPENDED: "Suspended",
};
export function caseStateLabel(state: string): string {
  return caseStateLabels[state] ?? state.replaceAll("_", " ");
}

const outcomeLabels: Record<string, string> = {
  VERIFIED: "Verified against the current registry record",
  ADVERSE: "No longer valid: revoked, suspended or superseded",
  PENDING: "Issued but not yet final",
  NOT_DISCLOSED: "Not published for verification",
  NOT_FOUND: "Unknown verification code",
};
export function verificationOutcomeLabel(outcome: string): string {
  return outcomeLabels[outcome] ?? outcome;
}

export function citizenErrorMessage(status: number): string {
  if (status === 401 || status === 403) return "Sign in again to view your registry records.";
  if (status === 422) return "The registry rejected this request.";
  if (status >= 500) return "The registry is temporarily unavailable.";
  return "Connection interrupted. Try again when you are online.";
}

const stamp = (value: string): number | null => {
  const time = Date.parse(value);
  return Number.isFinite(time) ? time : null;
};

/** Newest recorded event time across a page, normalized to a comparable ISO string. */
export function newestRecordedAt(items: { recordedAt: string }[]): string | null {
  let newest: number | null = null;
  for (const item of items) {
    const time = stamp(item.recordedAt);
    if (time !== null && (newest === null || time > newest)) newest = time;
  }
  return newest === null ? null : new Date(newest).toISOString();
}

/** Advance the local per-principal read marker; it never moves backwards. */
export function advanceReadMarker(previous: string | null, items: { recordedAt: string }[]): string | null {
  const next = newestRecordedAt(items);
  if (next === null) return previous;
  if (previous === null) return next;
  const before = stamp(previous);
  return before === null || Date.parse(next) > before ? next : previous;
}

export function unreadCount(items: { recordedAt: string }[], lastSeen: string | null): number {
  const seen = lastSeen === null ? null : stamp(lastSeen);
  return items.filter(item => {
    const time = stamp(item.recordedAt);
    return time !== null && (seen === null || time > seen);
  }).length;
}
