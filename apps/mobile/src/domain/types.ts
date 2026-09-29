import type { components } from "../generated/field-api.d.ts";

/** Survey transport intake is separate from professional or legal acceptance. */
export type SyncState = "LOCAL_DRAFT" | "QUEUED" | "UPLOADING" | "SERVER_VALIDATING" |
  "ACCEPTED" | "PARTIAL" | "RETRY_REQUIRED" | "CONFLICT" | "AUTHORIZATION_REQUIRED";
export type Observation = {
  id: string;
  x: string;
  y: string;
  z: string | null;
  sourceSrid: number | null;
  sourceCrs: string;
  axes: "LONGITUDE_LATITUDE" | "EASTING_NORTHING";
  unit: "degree" | "m";
  verticalDatum: string | null;
  accuracyM: string | null;
  method: string;
  observedAt: string;
  role: "OBSERVATION" | "RING_CLOSURE";
};
export type Attachment = {
  fileId: string;
  sha256: string;
  byteLength: string;
  mediaType: "image/jpeg" | "image/png" | "application/pdf";
  purpose: "PHOTO" | "SURVEY_PLAN";
};
export type LocalAttachment = Attachment & { encryptedPath: string };
export type Assignment = components["schemas"]["Assignment"];
export type Draft = {
  surveyId: string;
  revision: number;
  assignment: Assignment;
  offlineGrantIds: string[];
  points: Observation[];
  attachments: LocalAttachment[];
  notes: string;
  landmarks: string;
  neighboringParcels: string;
  capturedFrom: string;
  savedAt: string;
};
export type SurveyManifest = {
  schema: "SL-DLRBVP_SURVEY_V1";
  operationId: string;
  principalId: string;
  deviceId: string;
  keyVersion: "1";
  surveyId: string;
  assignmentVersion: string;
  policyVersionId: string;
  baseVersionId: string | null;
  offlineGrantIds: string[];
  capturedFrom: string;
  capturedUntil: string;
  points: Observation[];
  attachments: Attachment[];
  notes: string;
  landmarks: string;
  neighboringParcels: string;
};
export type Receipt = components["schemas"]["Receipt"];
export type QueuedSurvey = {
  operationId: string;
  surveyId: string;
  draftRevision: number;
  manifest: string;
  signature: string;
  attachments: LocalAttachment[];
  state: SyncState;
  generation: number;
  attempts: number;
  nextAttemptAt: number;
  error: string | null;
  receipt: Receipt | null;
};
export type ClockObservation = { wallMs: number; elapsedMs: number; boot: string };
export type Grant = {
  iss: "sl-dlrbvp-offline";
  aud: "sl-dlrbvp-mobile-offline";
  sub: string;
  deviceId: string;
  surveyId: string;
  assignmentVersion: string;
  policyVersionId: string;
  iat: number;
  exp: number;
  jti: string;
};
