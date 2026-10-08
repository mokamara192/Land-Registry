import assert from "node:assert/strict";
import { test } from "node:test";
import {
  advanceReadMarker, caseStateLabel, citizenErrorMessage, newestRecordedAt,
  parseVerificationReference, unreadCount, verificationOutcomeLabel,
} from "../src/domain/citizen.ts";

const reference = "6f9619ff-8b86-4d01-b42d-00cf4fc964ff";

test("verification references accept only a bare uuid or a /v/ URL path", () => {
  assert.equal(parseVerificationReference(reference), reference);
  assert.equal(parseVerificationReference(reference.toUpperCase()), reference);
  assert.equal(parseVerificationReference(`  https://verify.example.sl/v/${reference}\n`), reference);
  assert.equal(parseVerificationReference(`http://localhost:3000/verify/v/${reference}?x=1`), reference);
  assert.throws(() => parseVerificationReference(""), /not a registry verification code/);
  assert.throws(() => parseVerificationReference("SL-SYNTHE-1"), /not a registry verification code/);
  assert.throws(() => parseVerificationReference(`javascript:alert(1)/v/${reference}`), /not a registry/);
  assert.throws(() => parseVerificationReference(`https://evil.example/v/${reference.slice(0, -1)}z`), /not a registry/);
  assert.throws(() => parseVerificationReference(`https://evil.example/path/${reference}`), /not a registry/);
  assert.throws(() => parseVerificationReference(reference.replace(/-/g, "")), /not a registry/);
});

test("read markers advance monotonically and count only newer updates", () => {
  const items = [
    { recordedAt: "2026-10-06T20:00:00.000000+00:00" },
    { recordedAt: "2026-10-06T21:00:00.000000+00:00" },
    { recordedAt: "2026-10-06T21:30:00.000000+00:00" },
  ];
  assert.equal(newestRecordedAt(items), "2026-10-06T21:30:00.000Z");
  assert.equal(newestRecordedAt([]), null);
  assert.equal(unreadCount(items, null), 3);
  assert.equal(unreadCount(items, "2026-10-06T21:00:00.000Z"), 1);
  assert.equal(unreadCount(items, "2026-10-06T22:00:00.000Z"), 0);
  const later = advanceReadMarker("2026-10-06T21:15:00.000Z", items);
  assert.equal(later, "2026-10-06T21:30:00.000Z");
  // The marker never moves backwards when an older page arrives.
  assert.equal(advanceReadMarker("2026-10-06T21:15:00.000Z", items.slice(0, 1)), "2026-10-06T21:15:00.000Z");
  assert.equal(advanceReadMarker(null, []), null);
  assert.equal(unreadCount([{ recordedAt: "not-a-date" }], null), 0);
});

test("citizen labels and status errors stay explicit", () => {
  assert.equal(caseStateLabel("UNDER_REVIEW"), "Under review");
  assert.equal(caseStateLabel("REGISTERED"), "Registered");
  assert.equal(caseStateLabel("SOMETHING_NEW"), "SOMETHING NEW");
  assert.equal(verificationOutcomeLabel("VERIFIED"), "Verified against the current registry record");
  assert.equal(verificationOutcomeLabel("NOT_FOUND"), "Unknown verification code");
  assert.match(citizenErrorMessage(403), /Sign in again/);
  assert.match(citizenErrorMessage(422), /rejected/);
  assert.match(citizenErrorMessage(503), /temporarily unavailable/);
  assert.match(citizenErrorMessage(0), /Connection interrupted/);
});
