import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import type { Context } from 'fabric-contract-api';

import { parseAnchorInput, stableStringify } from '../src/anchor';
import {
  ISSUE_INPUT_FIELDS,
  parseIssueInput,
  parseRevokeInput,
  sameFields,
} from '../src/certificate';
import {
  CERTIFICATE_ISSUED_EVENT,
  CERTIFICATE_REVOKED_EVENT,
  LandRegistryContract,
  REGISTRATION_ANCHORED_EVENT,
} from '../src/landRegistryContract';
import { FakeLedger } from './fakeLedger';

const REG = '7d1f0f3e-1b2c-4d5e-8f90-a1b2c3d4e5f6';
const PARCEL = '11111111-2222-4333-8444-555555555555';
const H1 = 'a'.repeat(64);
const H2 = 'b'.repeat(64);
const H3 = 'c'.repeat(64);

function anchor(overrides: Record<string, unknown> = {}): string {
  return JSON.stringify({
    anchorSchema: 'sl-dlrbvp/registration-anchor/v1',
    anchorId: `reg:v1:${REG}`,
    eventType: 'INITIAL_REGISTRATION',
    parcelId: PARCEL,
    parcelRef: 'SL-WAU-996005',
    registrationRef: REG,
    ownershipStateRef: `osr:v1:${REG}`,
    payloadHash: H1,
    geometryHash: H2,
    ownershipStateHash: H3,
    registeredAt: '2026-10-24T08:00:00.123456Z',
    ...overrides,
  });
}

async function expectCode(promise: Promise<unknown>, code: string): Promise<void> {
  await assert.rejects(promise, (err: Error) => {
    assert.match(err.message, new RegExp(`^${code}:`));
    return true;
  });
}

const contract = new LandRegistryContract();

describe('AnchorRegistration', () => {
  it('anchors a valid registration and emits a privacy-safe event', async () => {
    const ledger = new FakeLedger();
    const result = JSON.parse(
      await ledger.invoke('NLAMSP', (ctx) => contract.AnchorRegistration(ctx, anchor())),
    );
    assert.equal(result.status, 'ANCHORED');
    assert.equal(result.anchor.payloadHash, H1);
    assert.equal(result.anchor.txId, 'tx0001');
    assert.equal(result.anchor.submitterMspId, 'NLAMSP');
    assert.match(result.anchor.txTimestamp, /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/);
    assert.equal(ledger.events.length, 1);
    assert.equal(ledger.events[0].name, REGISTRATION_ANCHORED_EVENT);
    assert.deepEqual(Object.keys(JSON.parse(ledger.events[0].payload)).sort(), [
      'anchorId',
      'anchorSchema',
      'eventType',
      'parcelRef',
      'payloadHash',
    ]);
  });

  it('retrieves the stored anchor exactly', async () => {
    const ledger = new FakeLedger();
    await ledger.invoke('NLAMSP', (ctx) => contract.AnchorRegistration(ctx, anchor()));
    const got = JSON.parse(
      await ledger.invoke('NLAMSP', (ctx) => contract.GetRegistrationAnchor(ctx, `reg:v1:${REG}`)),
    );
    assert.equal(got.found, true);
    assert.equal(got.anchor.anchorId, `reg:v1:${REG}`);
    assert.equal(got.anchor.ownershipStateHash, H3);
  });

  it('treats an exact retry as a no-op replay (no second write, no second event)', async () => {
    const ledger = new FakeLedger();
    await ledger.invoke('NLAMSP', (ctx) => contract.AnchorRegistration(ctx, anchor()));
    const before = ledger.dump();
    const replay = JSON.parse(
      await ledger.invoke('NLAMSP', (ctx) => contract.AnchorRegistration(ctx, anchor())),
    );
    assert.equal(replay.status, 'ALREADY_ANCHORED');
    assert.equal(replay.anchor.txId, 'tx0001', 'replay returns the ORIGINAL transaction');
    assert.equal(ledger.dump(), before);
    assert.equal(ledger.events.length, 1);
  });

  it('refuses a conflicting anchor under the same business key', async () => {
    const ledger = new FakeLedger();
    await ledger.invoke('NLAMSP', (ctx) => contract.AnchorRegistration(ctx, anchor()));
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) =>
        contract.AnchorRegistration(ctx, anchor({ payloadHash: 'd'.repeat(64) })),
      ),
      'SL_ANCHOR_CONFLICT',
    );
  });

  it('refuses a second initial registration for the same parcel (duplicate logical anchor)', async () => {
    const ledger = new FakeLedger();
    await ledger.invoke('NLAMSP', (ctx) => contract.AnchorRegistration(ctx, anchor()));
    const other = '99999999-8888-4777-8666-555555555555';
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) =>
        contract.AnchorRegistration(
          ctx,
          anchor({
            anchorId: `reg:v1:${other}`,
            registrationRef: other,
            ownershipStateRef: `osr:v1:${other}`,
          }),
        ),
      ),
      'SL_PARCEL_ALREADY_ANCHORED',
    );
  });

  it('refuses an invoker that is not the NLA application organisation', async () => {
    const ledger = new FakeLedger();
    await expectCode(
      ledger.invoke('DLAMSP', (ctx) => contract.AnchorRegistration(ctx, anchor())),
      'SL_ACCESS_DENIED',
    );
    await expectCode(
      ledger.invoke('OtherMSP', (ctx) => contract.GetRegistrationAnchor(ctx, `reg:v1:${REG}`)),
      'SL_ACCESS_DENIED',
    );
    assert.equal(ledger.state.size, 0, 'a refused call writes nothing');
  });

  for (const [field, value] of [
    ['payloadHash', 'A'.repeat(64)],
    ['payloadHash', 'a'.repeat(63)],
    ['geometryHash', 'not-a-hash'],
    ['ownershipStateHash', ''],
    ['parcelId', 'not-a-uuid'],
    ['parcelRef', 'Aminata Kamara'],
    ['registeredAt', '2026-10-24 08:00:00'],
    ['ownershipStateRef', `reg:v1:${REG}`],
    ['anchorId', `reg:v1:${PARCEL}`],
  ] as const) {
    it(`rejects malformed ${field}=${JSON.stringify(value).slice(0, 24)}`, async () => {
      const ledger = new FakeLedger();
      await expectCode(
        ledger.invoke('NLAMSP', (ctx) =>
          contract.AnchorRegistration(ctx, anchor({ [field]: value })),
        ),
        'SL_VALIDATION',
      );
    });
  }

  it('rejects an unsupported schema version', async () => {
    const ledger = new FakeLedger();
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) =>
        contract.AnchorRegistration(ctx, anchor({ anchorSchema: 'sl-dlrbvp/registration-anchor/v2' })),
      ),
      'SL_SCHEMA_UNSUPPORTED',
    );
  });

  it('rejects an unsupported event type (transfers belong to M9)', async () => {
    const ledger = new FakeLedger();
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) =>
        contract.AnchorRegistration(ctx, anchor({ eventType: 'TRANSFER' })),
      ),
      'SL_VALIDATION',
    );
  });

  it('rejects missing fields', async () => {
    const ledger = new FakeLedger();
    const partial = JSON.parse(anchor());
    delete partial.ownershipStateHash;
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) => contract.AnchorRegistration(ctx, JSON.stringify(partial))),
      'SL_VALIDATION',
    );
  });

  it('rejects unknown fields so personal data cannot be added under a new key', async () => {
    const ledger = new FakeLedger();
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) =>
        contract.AnchorRegistration(ctx, anchor({ ownerName: 'Synthetic M6 Applicant' })),
      ),
      'SL_VALIDATION',
    );
  });

  it('rejects non-string field values and non-object JSON', async () => {
    const ledger = new FakeLedger();
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) => contract.AnchorRegistration(ctx, anchor({ parcelRef: 7 }))),
      'SL_VALIDATION',
    );
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) => contract.AnchorRegistration(ctx, '[1,2]')),
      'SL_VALIDATION',
    );
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) => contract.AnchorRegistration(ctx, '{bad json')),
      'SL_VALIDATION',
    );
  });
});

describe('VerifyRegistration', () => {
  it('reports a match and a mismatch without changing state', async () => {
    const ledger = new FakeLedger();
    await ledger.invoke('NLAMSP', (ctx) => contract.AnchorRegistration(ctx, anchor()));
    const before = ledger.dump();
    const match = JSON.parse(
      await ledger.invoke('DLAMSP', (ctx) => contract.VerifyRegistration(ctx, `reg:v1:${REG}`, H1)),
    );
    const mismatch = JSON.parse(
      await ledger.invoke('NLAMSP', (ctx) => contract.VerifyRegistration(ctx, `reg:v1:${REG}`, H2)),
    );
    assert.equal(match.match, true);
    assert.equal(mismatch.match, false);
    assert.equal(mismatch.anchoredPayloadHash, H1);
    assert.equal(ledger.dump(), before);
  });

  it('reports a missing anchor as not found', async () => {
    const ledger = new FakeLedger();
    const result = JSON.parse(
      await ledger.invoke('NLAMSP', (ctx) => contract.VerifyRegistration(ctx, `reg:v1:${REG}`, H1)),
    );
    assert.deepEqual(result, { anchorId: `reg:v1:${REG}`, found: false, match: false });
  });
});

describe('GetParcelHistory', () => {
  it('returns the registration event with its key history', async () => {
    const ledger = new FakeLedger();
    await ledger.invoke('NLAMSP', (ctx) => contract.AnchorRegistration(ctx, anchor()));
    const history = JSON.parse(
      await ledger.invoke('NLAMSP', (ctx) => contract.GetParcelHistory(ctx, PARCEL)),
    );
    assert.equal(history.parcelId, PARCEL);
    assert.equal(history.events.length, 1);
    assert.equal(history.events[0].eventType, 'INITIAL_REGISTRATION');
    assert.equal(history.events[0].keyHistory.length, 1);
    assert.equal(history.events[0].keyHistory[0].txId, 'tx0001');
  });

  it('returns an empty history for an unknown parcel and validates the id', async () => {
    const ledger = new FakeLedger();
    const empty = JSON.parse(
      await ledger.invoke('NLAMSP', (ctx) => contract.GetParcelHistory(ctx, PARCEL)),
    );
    assert.deepEqual(empty.events, []);
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) => contract.GetParcelHistory(ctx, 'SL-WAU-996005')),
      'SL_VALIDATION',
    );
  });
});

describe('ListAnchors and privacy', () => {
  it('stores only identifiers, commitments and timestamps', async () => {
    const ledger = new FakeLedger();
    await ledger.invoke('NLAMSP', (ctx) => contract.AnchorRegistration(ctx, anchor()));
    const listed = JSON.parse(
      await ledger.invoke('NLAMSP', (ctx) => contract.ListAnchors(ctx, '10', '')),
    );
    assert.equal(listed.anchors.length, 1);
    assert.deepEqual(Object.keys(listed.anchors[0]).sort(), [
      'anchorId',
      'anchorSchema',
      'docType',
      'eventType',
      'geometryHash',
      'ownershipStateHash',
      'ownershipStateRef',
      'parcelId',
      'parcelRef',
      'payloadHash',
      'registeredAt',
      'registrationRef',
      'submitterMspId',
      'txId',
      'txTimestamp',
    ]);
    const everything = ledger.dump();
    assert.doesNotMatch(everything, /@|\+232|Synthetic M6 Applicant|PROOF_OF_CLAIM/);
  });

  it('bounds the page size', async () => {
    const ledger = new FakeLedger();
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) => contract.ListAnchors(ctx, '1000', '')),
      'SL_VALIDATION',
    );
  });
});

describe('determinism helpers', () => {
  it('serialises with sorted keys regardless of insertion order', () => {
    assert.equal(stableStringify({ b: 1, a: { d: 2, c: [3, { f: 4, e: 5 }] } }),
      '{"a":{"c":[3,{"e":5,"f":4}],"d":2},"b":1}');
  });

  it('parses the documented input contract', () => {
    assert.equal(parseAnchorInput(anchor()).parcelRef, 'SL-WAU-996005');
  });

  it('reports contract metadata to readers', async () => {
    const ledger = new FakeLedger();
    const info = JSON.parse(await ledger.invoke('DLAMSP', (ctx) => contract.GetContractInfo(ctx)));
    assert.equal(info.contract, 'landregistry');
    // 1.1.0 (PR1-M8) added the certificate schema; 1.2.0 (PR1-M9) the transfer schema.
    assert.deepEqual(info.supportedSchemas, [
      'sl-dlrbvp/registration-anchor/v1',
      'sl-dlrbvp/certificate-anchor/v1',
      'sl-dlrbvp/transfer-anchor/v1',
    ]);
  });
});

// ---------------------------------------------------------------------------
// PR1-M8 prototype certificates (chaincode 1.1.0)
// ---------------------------------------------------------------------------

const CERT = '22222222-3333-4444-8555-666666666666';
const CERT2 = '33333333-4444-4555-8666-777777777777';
const CERT3 = '55555555-6666-4777-8888-999999999999';
/** A UUID with hex letters, so its upper-cased form is genuinely non-canonical. */
const HEX_CERT = 'abcdef12-3456-4789-8abc-def012345678';
const REVOCATION_REF = '44444444-5555-4666-8777-888888888888';
const PDF = 'd'.repeat(64);
const SNAPSHOT = 'e'.repeat(64);
const REASON = 'f'.repeat(64);
const CERT_KEY = `cert:v1:${CERT}`;

function certificate(overrides: Record<string, unknown> = {}, id: string = CERT): string {
  return JSON.stringify({
    certificateSchema: 'sl-dlrbvp/certificate-anchor/v1',
    certificateKey: `cert:v1:${id}`,
    eventType: 'CERTIFICATE_ISSUED',
    certificateId: id,
    certificateNumber: 'SLP-2026-7K3M-9XQ2',
    parcelId: PARCEL,
    parcelRef: 'SL-WAU-996005',
    registrationRef: REG,
    registrationAnchorKey: `reg:v1:${REG}`,
    registrationPayloadHash: H1,
    ownershipStateRef: `osr:v1:${REG}`,
    pdfSha256: PDF,
    snapshotSha256: SNAPSHOT,
    templateVersion: 'pr1-certificate/1.0.0',
    issuanceContext: 'INITIAL_REGISTRATION',
    generatedAt: '2026-10-24T08:30:00.123456Z',
    ...overrides,
  });
}

function revocation(overrides: Record<string, unknown> = {}, id: string = CERT): string {
  return JSON.stringify({
    certificateSchema: 'sl-dlrbvp/certificate-anchor/v1',
    certificateKey: `cert:v1:${id}`,
    eventType: 'CERTIFICATE_REVOKED',
    certificateId: id,
    revocationRef: REVOCATION_REF,
    reasonCode: 'SYNTHETIC_TEST',
    reasonSha256: REASON,
    revokedAt: '2026-10-25T08:00:00.000001Z',
    ...overrides,
  });
}

const ISSUANCE_RECORD_KEYS = [
  'certificateId',
  'certificateKey',
  'certificateNumber',
  'certificateSchema',
  'docType',
  'eventType',
  'generatedAt',
  'issuanceContext',
  'ownershipStateRef',
  'parcelId',
  'parcelRef',
  'pdfSha256',
  'registrationAnchorKey',
  'registrationPayloadHash',
  'registrationRef',
  'snapshotSha256',
  'submitterMspId',
  'templateVersion',
  'txId',
  'txTimestamp',
];

const REVOCATION_RECORD_KEYS = [
  'certificateId',
  'certificateKey',
  'certificateSchema',
  'docType',
  'eventType',
  'reasonCode',
  'reasonSha256',
  'revocationRef',
  'revokedAt',
  'submitterMspId',
  'txId',
  'txTimestamp',
];

const ANCHOR_RECORD_KEYS = [
  'anchorId',
  'anchorSchema',
  'docType',
  'eventType',
  'geometryHash',
  'ownershipStateHash',
  'ownershipStateRef',
  'parcelId',
  'parcelRef',
  'payloadHash',
  'registeredAt',
  'registrationRef',
  'submitterMspId',
  'txId',
  'txTimestamp',
];

/** Same composite-key encoding as FakeLedger.createCompositeKey. */
function compositeKey(type: string, attrs: string[]): string {
  return `\u0000${type}\u0000${attrs.map((a) => `${a}\u0000`).join('')}`;
}

function historyCount(ledger: FakeLedger): number {
  return [...ledger.history.values()].reduce((n, list) => n + list.length, 0);
}

/** A ledger holding the standard registration anchor (tx0001). */
async function anchoredLedger(): Promise<FakeLedger> {
  const ledger = new FakeLedger();
  await ledger.invoke('NLAMSP', (ctx) => contract.AnchorRegistration(ctx, anchor()));
  return ledger;
}

/** Anchor (tx0001) + certificate CERT issued (tx0002). */
async function issuedLedger(): Promise<FakeLedger> {
  const ledger = await anchoredLedger();
  await ledger.invoke('NLAMSP', (ctx) => contract.IssueCertificate(ctx, certificate()));
  return ledger;
}

describe('IssueCertificate', () => {
  it('issues a certificate bound to the registration anchor and emits a privacy-safe event', async () => {
    const ledger = await anchoredLedger();
    const result = JSON.parse(
      await ledger.invoke('NLAMSP', (ctx) => contract.IssueCertificate(ctx, certificate())),
    );
    assert.equal(result.status, 'ISSUED');
    assert.equal(result.certificate.certificateKey, CERT_KEY);
    assert.equal(result.certificate.docType, 'certificateIssuance');
    assert.equal(result.certificate.pdfSha256, PDF);
    assert.equal(result.certificate.txId, 'tx0002');
    assert.equal(result.certificate.submitterMspId, 'NLAMSP');
    assert.match(result.certificate.txTimestamp, /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/);
    assert.deepEqual(Object.keys(result.certificate).sort(), ISSUANCE_RECORD_KEYS);
    assert.equal(ledger.events.length, 2);
    assert.equal(ledger.events[1].name, CERTIFICATE_ISSUED_EVENT);
    assert.deepEqual(JSON.parse(ledger.events[1].payload), {
      certificateKey: CERT_KEY,
      certificateSchema: 'sl-dlrbvp/certificate-anchor/v1',
      parcelRef: 'SL-WAU-996005',
      pdfSha256: PDF,
    });
    assert.ok(ledger.state.has(compositeKey('parcelCertificate', [PARCEL, CERT_KEY])));
  });

  it('retrieves the issued certificate with status ISSUED and no revocation', async () => {
    const ledger = await issuedLedger();
    const got = JSON.parse(
      await ledger.invoke('DLAMSP', (ctx) => contract.GetCertificate(ctx, CERT_KEY)),
    );
    assert.equal(got.found, true);
    assert.equal(got.certificateKey, CERT_KEY);
    assert.equal(got.status, 'ISSUED');
    assert.equal(got.revocation, null);
    assert.equal(got.certificate.certificateNumber, 'SLP-2026-7K3M-9XQ2');
    assert.equal(got.certificate.snapshotSha256, SNAPSHOT);
  });

  it('reports an unknown certificate as not found and validates the key', async () => {
    const ledger = await anchoredLedger();
    const got = JSON.parse(
      await ledger.invoke('NLAMSP', (ctx) => contract.GetCertificate(ctx, CERT_KEY)),
    );
    assert.deepEqual(got, { found: false, certificateKey: CERT_KEY });
    // CERT is all digits, so an upper-cased variant needs hex letters to differ.
    for (const bad of [CERT, `reg:v1:${CERT}`, `cert:v1:${HEX_CERT.toUpperCase()}`, '']) {
      await expectCode(
        ledger.invoke('NLAMSP', (ctx) => contract.GetCertificate(ctx, bad)),
        'SL_VALIDATION',
      );
    }
  });

  it('treats an exact retry as a no-op replay (ALREADY_ISSUED, no write, no event)', async () => {
    const ledger = await issuedLedger();
    const before = ledger.dump();
    const writesBefore = historyCount(ledger);
    const replay = JSON.parse(
      await ledger.invoke('NLAMSP', (ctx) => contract.IssueCertificate(ctx, certificate())),
    );
    assert.equal(replay.status, 'ALREADY_ISSUED');
    assert.equal(replay.certificate.txId, 'tx0002', 'replay returns the ORIGINAL transaction');
    assert.equal(ledger.dump(), before);
    assert.equal(historyCount(ledger), writesBefore);
    assert.equal(ledger.events.length, 2);
  });

  it('refuses different content under the same certificate key', async () => {
    const ledger = await issuedLedger();
    for (const overrides of [
      { pdfSha256: '1'.repeat(64) },
      { snapshotSha256: '2'.repeat(64) },
      { certificateNumber: 'SLP-2026-AAAA-BBBB' },
      { templateVersion: 'pr1-certificate/1.0.1' },
      { generatedAt: '2026-10-24T08:31:00.123456Z' },
    ]) {
      await expectCode(
        ledger.invoke('NLAMSP', (ctx) => contract.IssueCertificate(ctx, certificate(overrides))),
        'SL_CERTIFICATE_CONFLICT',
      );
    }
  });

  it('refuses a certificate whose registration anchor is not on the ledger', async () => {
    const ledger = new FakeLedger();
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) => contract.IssueCertificate(ctx, certificate())),
      'SL_REGISTRATION_ANCHOR_MISSING',
    );
    assert.equal(ledger.state.size, 0, 'a refused call writes nothing');
  });

  it('refuses a certificate that does not match the registration anchor', async () => {
    const otherParcel = '66666666-7777-4888-8999-aaaaaaaaaaaa';
    for (const overrides of [
      { registrationPayloadHash: H2 },
      { parcelRef: 'SL-WAU-996006' },
      { parcelId: otherParcel },
    ]) {
      const ledger = await anchoredLedger();
      const before = ledger.dump();
      await expectCode(
        ledger.invoke('NLAMSP', (ctx) => contract.IssueCertificate(ctx, certificate(overrides))),
        'SL_REGISTRATION_ANCHOR_MISMATCH',
      );
      assert.equal(ledger.dump(), before);
    }
  });

  it('refuses a second certificate while the parcel has an active one', async () => {
    const ledger = await issuedLedger();
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) => contract.IssueCertificate(ctx, certificate({}, CERT2))),
      'SL_PARCEL_CERTIFICATE_ACTIVE',
    );
  });

  it('allows a new certificate once the previous one is revoked, then guards it again', async () => {
    const ledger = await issuedLedger();
    await ledger.invoke('NLAMSP', (ctx) => contract.RevokeCertificate(ctx, revocation()));
    const second = JSON.parse(
      await ledger.invoke('NLAMSP', (ctx) =>
        contract.IssueCertificate(ctx, certificate({ certificateNumber: 'SLP-2026-AAAA-BBBB' }, CERT2)),
      ),
    );
    assert.equal(second.status, 'ISSUED');
    assert.equal(second.certificate.certificateKey, `cert:v1:${CERT2}`);
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) => contract.IssueCertificate(ctx, certificate({}, CERT3))),
      'SL_PARCEL_CERTIFICATE_ACTIVE',
    );
  });

  it('refuses issue and revoke by an organisation other than NLA; DLA may read', async () => {
    const ledger = await anchoredLedger();
    const before = ledger.dump();
    await expectCode(
      ledger.invoke('DLAMSP', (ctx) => contract.IssueCertificate(ctx, certificate())),
      'SL_ACCESS_DENIED',
    );
    assert.equal(ledger.dump(), before, 'a refused issue writes nothing');

    await ledger.invoke('NLAMSP', (ctx) => contract.IssueCertificate(ctx, certificate()));
    const issued = ledger.dump();
    await expectCode(
      ledger.invoke('DLAMSP', (ctx) => contract.RevokeCertificate(ctx, revocation())),
      'SL_ACCESS_DENIED',
    );
    await expectCode(
      ledger.invoke('OtherMSP', (ctx) => contract.RevokeCertificate(ctx, revocation())),
      'SL_ACCESS_DENIED',
    );
    assert.equal(ledger.dump(), issued, 'a refused revoke writes nothing');

    const read = JSON.parse(
      await ledger.invoke('DLAMSP', (ctx) => contract.GetCertificate(ctx, CERT_KEY)),
    );
    assert.equal(read.found, true);
    const verified = JSON.parse(
      await ledger.invoke('DLAMSP', (ctx) => contract.VerifyCertificate(ctx, CERT_KEY, PDF)),
    );
    assert.equal(verified.match, true);
    const readers: Array<(ctx: Context) => Promise<string>> = [
      (ctx) => contract.GetCertificate(ctx, CERT_KEY),
      (ctx) => contract.VerifyCertificate(ctx, CERT_KEY, PDF),
      (ctx) => contract.GetCertificateHistory(ctx, CERT_KEY),
      (ctx) => contract.ListCertificates(ctx, '10', ''),
    ];
    for (const call of readers) {
      await expectCode(ledger.invoke('OtherMSP', call), 'SL_ACCESS_DENIED');
    }
  });

  for (const [field, value] of [
    ['certificateId', 'not-a-uuid'],
    ['certificateId', HEX_CERT.toUpperCase()],
    ['certificateKey', `cert:v1:${CERT2}`],
    ['certificateKey', `reg:v1:${CERT}`],
    ['certificateNumber', 'SLP-2026-ILOU-0000'],
    ['certificateNumber', 'slp-2026-7k3m-9xq2'],
    ['certificateNumber', 'SLP-26-7K3M-9XQ2'],
    ['parcelId', 'not-a-uuid'],
    ['parcelRef', 'Aminata Kamara'],
    ['registrationRef', 'SL-WAU-996005'],
    ['registrationAnchorKey', `reg:v1:${PARCEL}`],
    ['registrationAnchorKey', REG],
    ['registrationPayloadHash', ''],
    ['ownershipStateRef', `reg:v1:${REG}`],
    ['pdfSha256', 'A'.repeat(64)],
    ['snapshotSha256', 'a'.repeat(63)],
    ['templateVersion', 'X'],
    ['templateVersion', '-bad-template'],
    ['templateVersion', 'a'.repeat(65)],
    // TRANSFER is a valid context since 1.2.0 (PR1-M9); see the transfer tests.
    ['issuanceContext', 'SUBDIVISION'],
    ['issuanceContext', ''],
    ['generatedAt', '2026-10-24 08:30:00'],
    ['generatedAt', '2026-10-24T08:30:00.123Z'],
    ['generatedAt', '2026-13-01T08:30:00.123456Z'],
  ] as const) {
    it(`rejects malformed ${field}=${JSON.stringify(value).slice(0, 24)}`, async () => {
      const ledger = await anchoredLedger();
      const before = ledger.dump();
      await expectCode(
        ledger.invoke('NLAMSP', (ctx) =>
          contract.IssueCertificate(ctx, certificate({ [field]: value })),
        ),
        'SL_VALIDATION',
      );
      assert.equal(ledger.dump(), before);
    });
  }

  it('accepts a different ownershipStateRef (M9 transfers use other ids)', async () => {
    const ledger = await anchoredLedger();
    const result = JSON.parse(
      await ledger.invoke('NLAMSP', (ctx) =>
        contract.IssueCertificate(ctx, certificate({ ownershipStateRef: `osr:v1:${CERT3}` })),
      ),
    );
    assert.equal(result.status, 'ISSUED');
  });

  it('rejects unknown fields so personal data cannot be added under a new key', async () => {
    const ledger = await anchoredLedger();
    for (const extra of [
      { ownerName: 'Synthetic M8 Owner' },
      { s3Key: 'certificates/x.pdf' },
      { ownerEmail: 'owner@example.invalid' },
    ]) {
      await expectCode(
        ledger.invoke('NLAMSP', (ctx) => contract.IssueCertificate(ctx, certificate(extra))),
        'SL_VALIDATION',
      );
    }
  });

  it('rejects missing fields, non-string values and malformed JSON', async () => {
    const ledger = await anchoredLedger();
    const partial = JSON.parse(certificate());
    delete partial.pdfSha256;
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) => contract.IssueCertificate(ctx, JSON.stringify(partial))),
      'SL_VALIDATION',
    );
    for (const arg of [
      certificate({ parcelRef: 7 }),
      certificate({ certificateId: null }),
      certificate({ generatedAt: { at: 'now' } }),
      '[1,2]',
      '{bad json',
      '',
      'null',
      JSON.stringify({ padding: 'x'.repeat(5000) }),
    ]) {
      await expectCode(
        ledger.invoke('NLAMSP', (ctx) => contract.IssueCertificate(ctx, arg)),
        'SL_VALIDATION',
      );
    }
  });

  it('rejects an unsupported certificate schema', async () => {
    const ledger = await anchoredLedger();
    for (const schema of ['sl-dlrbvp/certificate-anchor/v2', 'sl-dlrbvp/registration-anchor/v1']) {
      await expectCode(
        ledger.invoke('NLAMSP', (ctx) =>
          contract.IssueCertificate(ctx, certificate({ certificateSchema: schema })),
        ),
        'SL_SCHEMA_UNSUPPORTED',
      );
    }
  });

  it('rejects a wrong event type', async () => {
    const ledger = await anchoredLedger();
    for (const eventType of ['CERTIFICATE_REVOKED', 'INITIAL_REGISTRATION', 'certificate_issued']) {
      await expectCode(
        ledger.invoke('NLAMSP', (ctx) =>
          contract.IssueCertificate(ctx, certificate({ eventType })),
        ),
        'SL_VALIDATION',
      );
    }
  });
});

describe('RevokeCertificate', () => {
  it('revokes an issued certificate and emits a privacy-safe event', async () => {
    const ledger = await issuedLedger();
    const result = JSON.parse(
      await ledger.invoke('NLAMSP', (ctx) => contract.RevokeCertificate(ctx, revocation())),
    );
    assert.equal(result.status, 'REVOKED');
    assert.equal(result.revocation.docType, 'certificateRevocation');
    assert.equal(result.revocation.txId, 'tx0003');
    assert.equal(result.revocation.reasonCode, 'SYNTHETIC_TEST');
    assert.equal(result.revocation.submitterMspId, 'NLAMSP');
    assert.deepEqual(Object.keys(result.revocation).sort(), REVOCATION_RECORD_KEYS);
    assert.equal(result.certificate.txId, 'tx0002');
    assert.equal(ledger.events.length, 3);
    assert.equal(ledger.events[2].name, CERTIFICATE_REVOKED_EVENT);
    assert.deepEqual(JSON.parse(ledger.events[2].payload), {
      certificateKey: CERT_KEY,
      reasonCode: 'SYNTHETIC_TEST',
    });
  });

  it('treats an exact retry as a no-op replay (ALREADY_REVOKED)', async () => {
    const ledger = await issuedLedger();
    await ledger.invoke('NLAMSP', (ctx) => contract.RevokeCertificate(ctx, revocation()));
    const before = ledger.dump();
    const writesBefore = historyCount(ledger);
    const replay = JSON.parse(
      await ledger.invoke('NLAMSP', (ctx) => contract.RevokeCertificate(ctx, revocation())),
    );
    assert.equal(replay.status, 'ALREADY_REVOKED');
    assert.equal(replay.revocation.txId, 'tx0003');
    assert.equal(replay.certificate.txId, 'tx0002');
    assert.equal(ledger.dump(), before);
    assert.equal(historyCount(ledger), writesBefore);
    assert.equal(ledger.events.length, 3);
  });

  it('refuses a different revocation of an already revoked certificate', async () => {
    const ledger = await issuedLedger();
    await ledger.invoke('NLAMSP', (ctx) => contract.RevokeCertificate(ctx, revocation()));
    for (const overrides of [
      { reasonCode: 'ISSUED_IN_ERROR' },
      { reasonSha256: '9'.repeat(64) },
      { revocationRef: CERT3 },
      { revokedAt: '2026-10-26T08:00:00.000001Z' },
    ]) {
      await expectCode(
        ledger.invoke('NLAMSP', (ctx) => contract.RevokeCertificate(ctx, revocation(overrides))),
        'SL_CERTIFICATE_CONFLICT',
      );
    }
  });

  it('refuses to revoke a certificate that was never issued', async () => {
    const ledger = await anchoredLedger();
    const before = ledger.dump();
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) => contract.RevokeCertificate(ctx, revocation())),
      'SL_CERTIFICATE_NOT_FOUND',
    );
    assert.equal(ledger.dump(), before);
  });

  it('never modifies the issuance record', async () => {
    const ledger = await issuedLedger();
    const issuanceKey = compositeKey('certificate', [CERT_KEY]);
    const before = Buffer.from(ledger.state.get(issuanceKey)!).toString('utf8');
    await ledger.invoke('NLAMSP', (ctx) => contract.RevokeCertificate(ctx, revocation()));
    assert.equal(Buffer.from(ledger.state.get(issuanceKey)!).toString('utf8'), before);
    assert.equal(ledger.history.get(issuanceKey)?.length, 1);
    assert.ok(ledger.state.has(compositeKey('certificateRevocation', [CERT_KEY])));
  });

  it('reports status REVOKED with the revocation record', async () => {
    const ledger = await issuedLedger();
    await ledger.invoke('NLAMSP', (ctx) => contract.RevokeCertificate(ctx, revocation()));
    const got = JSON.parse(
      await ledger.invoke('DLAMSP', (ctx) => contract.GetCertificate(ctx, CERT_KEY)),
    );
    assert.equal(got.found, true);
    assert.equal(got.status, 'REVOKED');
    assert.equal(got.revocation.revocationRef, REVOCATION_REF);
    assert.equal(got.certificate.txId, 'tx0002');
  });

  for (const [field, value] of [
    ['certificateId', 'not-a-uuid'],
    ['certificateKey', `cert:v1:${CERT2}`],
    ['revocationRef', 'not-a-uuid'],
    ['reasonCode', 'OTHER'],
    ['reasonCode', 'synthetic_test'],
    ['reasonSha256', 'zz'],
    ['revokedAt', '2026-10-25'],
    ['revokedAt', '2026-13-01T08:00:00.000001Z'],
    ['eventType', 'CERTIFICATE_ISSUED'],
  ] as const) {
    it(`rejects malformed revocation ${field}=${JSON.stringify(value).slice(0, 24)}`, async () => {
      const ledger = await issuedLedger();
      const before = ledger.dump();
      await expectCode(
        ledger.invoke('NLAMSP', (ctx) =>
          contract.RevokeCertificate(ctx, revocation({ [field]: value })),
        ),
        'SL_VALIDATION',
      );
      assert.equal(ledger.dump(), before);
    });
  }

  it('rejects unknown, missing and non-string revocation fields and a wrong schema', async () => {
    const ledger = await issuedLedger();
    const partial = JSON.parse(revocation());
    delete partial.reasonSha256;
    for (const arg of [
      revocation({ reasonText: 'free text is never stored' }),
      JSON.stringify(partial),
      revocation({ reasonCode: 1 }),
      '{}',
    ]) {
      await expectCode(
        ledger.invoke('NLAMSP', (ctx) => contract.RevokeCertificate(ctx, arg)),
        'SL_VALIDATION',
      );
    }
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) =>
        contract.RevokeCertificate(
          ctx,
          revocation({ certificateSchema: 'sl-dlrbvp/certificate-anchor/v2' }),
        ),
      ),
      'SL_SCHEMA_UNSUPPORTED',
    );
  });
});

describe('VerifyCertificate', () => {
  it('reports a match and a mismatch without changing state', async () => {
    const ledger = await issuedLedger();
    const before = ledger.dump();
    const match = JSON.parse(
      await ledger.invoke('DLAMSP', (ctx) => contract.VerifyCertificate(ctx, CERT_KEY, PDF)),
    );
    const mismatch = JSON.parse(
      await ledger.invoke('NLAMSP', (ctx) => contract.VerifyCertificate(ctx, CERT_KEY, H2)),
    );
    assert.deepEqual(match, {
      certificateKey: CERT_KEY,
      found: true,
      match: true,
      status: 'ISSUED',
      issuedTxId: 'tx0002',
      revoked: false,
      // 1.2.0 (PR1-M9): supersession by an anchored ownership transfer.
      superseded: false,
    });
    assert.equal(mismatch.match, false);
    assert.equal(mismatch.found, true);
    assert.equal(ledger.dump(), before);
  });

  it('reports a revoked certificate as revoked even when the hash matches', async () => {
    const ledger = await issuedLedger();
    await ledger.invoke('NLAMSP', (ctx) => contract.RevokeCertificate(ctx, revocation()));
    const result = JSON.parse(
      await ledger.invoke('NLAMSP', (ctx) => contract.VerifyCertificate(ctx, CERT_KEY, PDF)),
    );
    assert.equal(result.match, true);
    assert.equal(result.status, 'REVOKED');
    assert.equal(result.revoked, true);
  });

  it('reports a missing certificate as not found and validates arguments', async () => {
    const ledger = new FakeLedger();
    const result = JSON.parse(
      await ledger.invoke('NLAMSP', (ctx) => contract.VerifyCertificate(ctx, CERT_KEY, PDF)),
    );
    assert.deepEqual(result, {
      certificateKey: CERT_KEY,
      found: false,
      match: false,
      status: null,
      issuedTxId: null,
      revoked: false,
    });
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) => contract.VerifyCertificate(ctx, CERT_KEY, 'A'.repeat(64))),
      'SL_VALIDATION',
    );
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) => contract.VerifyCertificate(ctx, CERT, PDF)),
      'SL_VALIDATION',
    );
  });
});

describe('GetCertificateHistory', () => {
  it('returns issuance then revocation, each with its key history', async () => {
    const ledger = await issuedLedger();
    await ledger.invoke('NLAMSP', (ctx) => contract.RevokeCertificate(ctx, revocation()));
    const history = JSON.parse(
      await ledger.invoke('DLAMSP', (ctx) => contract.GetCertificateHistory(ctx, CERT_KEY)),
    );
    assert.equal(history.certificateKey, CERT_KEY);
    assert.deepEqual(
      history.events.map((e: { type: string }) => e.type),
      ['ISSUANCE', 'REVOCATION'],
    );
    assert.equal(history.events[0].record.txId, 'tx0002');
    assert.equal(history.events[1].record.txId, 'tx0003');
    assert.deepEqual(
      history.events[0].keyHistory.map((h: { txId: string }) => h.txId),
      ['tx0002'],
    );
    assert.deepEqual(
      history.events[1].keyHistory.map((h: { txId: string }) => h.txId),
      ['tx0003'],
    );
    assert.equal(history.events[0].keyHistory[0].isDelete, false);
    assert.ok(history.events[0].record.txTimestamp < history.events[1].record.txTimestamp);
  });

  it('returns an empty history for an unknown certificate and validates the key', async () => {
    const ledger = new FakeLedger();
    const empty = JSON.parse(
      await ledger.invoke('NLAMSP', (ctx) => contract.GetCertificateHistory(ctx, CERT_KEY)),
    );
    assert.deepEqual(empty, { certificateKey: CERT_KEY, events: [] });
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) => contract.GetCertificateHistory(ctx, PARCEL)),
      'SL_VALIDATION',
    );
  });
});

describe('ListCertificates and certificate privacy', () => {
  it('lists issuance records only, with exactly the specified fields', async () => {
    const ledger = await issuedLedger();
    await ledger.invoke('NLAMSP', (ctx) => contract.RevokeCertificate(ctx, revocation()));
    await ledger.invoke('NLAMSP', (ctx) =>
      contract.IssueCertificate(ctx, certificate({ certificateNumber: 'SLP-2026-AAAA-BBBB' }, CERT2)),
    );
    const listed = JSON.parse(
      await ledger.invoke('DLAMSP', (ctx) => contract.ListCertificates(ctx, '10', '')),
    );
    assert.equal(listed.certificates.length, 2);
    assert.equal(listed.fetched, 2);
    for (const record of listed.certificates) {
      assert.equal(record.docType, 'certificateIssuance');
      assert.deepEqual(Object.keys(record).sort(), ISSUANCE_RECORD_KEYS);
    }
    const page = JSON.parse(
      await ledger.invoke('NLAMSP', (ctx) => contract.ListCertificates(ctx, '1', '')),
    );
    assert.equal(page.certificates.length, 1);
    assert.notEqual(page.bookmark, '');
  });

  it('bounds the page size', async () => {
    const ledger = new FakeLedger();
    for (const size of ['0', '1000', 'ten']) {
      await expectCode(
        ledger.invoke('NLAMSP', (ctx) => contract.ListCertificates(ctx, size, '')),
        'SL_VALIDATION',
      );
    }
  });

  it('stores only identifiers, commitments, codes and timestamps', async () => {
    const ledger = await issuedLedger();
    await ledger.invoke('NLAMSP', (ctx) => contract.RevokeCertificate(ctx, revocation()));
    for (const [key, bytes] of ledger.state) {
      const value = JSON.parse(Buffer.from(bytes).toString('utf8')) as Record<string, unknown>;
      const keys = Object.keys(value).sort();
      if (value.docType === 'certificateIssuance') {
        assert.deepEqual(keys, ISSUANCE_RECORD_KEYS, key);
      } else if (value.docType === 'certificateRevocation') {
        assert.deepEqual(keys, REVOCATION_RECORD_KEYS, key);
      } else if (value.docType === 'registrationAnchor') {
        assert.deepEqual(keys, ANCHOR_RECORD_KEYS, key);
      } else if (key.startsWith('\u0000parcelCertificate\u0000')) {
        assert.deepEqual(keys, ['certificateKey'], key);
      } else {
        assert.ok(key.startsWith('\u0000parcelAnchor\u0000'), `unexpected state key ${key}`);
        assert.deepEqual(keys, ['anchorId'], key);
      }
      for (const field of Object.values(value)) {
        assert.equal(typeof field, 'string', `non-string value under ${key}`);
      }
    }
    assert.equal(ledger.state.size, 5);
    // Case-sensitive on purpose: the reason code SYNTHETIC_TEST is allowed.
    assert.doesNotMatch(ledger.dump(), /@|\+232|Synthetic|Aminata|Kamara|s3:|\.pdf|https?:/);
  });
});

describe('certificate helpers and contract info', () => {
  it('parses the documented certificate and revocation contracts', () => {
    assert.equal(parseIssueInput(certificate()).certificateKey, CERT_KEY);
    assert.equal(parseRevokeInput(revocation()).reasonCode, 'SYNTHETIC_TEST');
    assert.equal(ISSUE_INPUT_FIELDS.length, 16);
  });

  it('compares only the listed fields', () => {
    const a = parseIssueInput(certificate());
    const b = parseIssueInput(certificate({ pdfSha256: '1'.repeat(64) }));
    assert.equal(sameFields(a, a, ISSUE_INPUT_FIELDS), true);
    assert.equal(sameFields(a, b, ISSUE_INPUT_FIELDS), false);
    assert.equal(sameFields(a, b, ['certificateKey', 'parcelId']), true);
  });

  it('reports version 1.2.0 with the certificate and transfer schemas and event types', async () => {
    const ledger = new FakeLedger();
    const info = JSON.parse(await ledger.invoke('NLAMSP', (ctx) => contract.GetContractInfo(ctx)));
    assert.equal(info.version, '1.2.0');
    assert.equal(info.prototype, true);
    assert.ok(info.supportedSchemas.includes('sl-dlrbvp/certificate-anchor/v1'));
    assert.ok(info.supportedSchemas.includes('sl-dlrbvp/registration-anchor/v1'));
    assert.ok(info.supportedSchemas.includes('sl-dlrbvp/transfer-anchor/v1'));
    assert.deepEqual(info.supportedEventTypes, [
      'INITIAL_REGISTRATION',
      'CERTIFICATE_ISSUED',
      'CERTIFICATE_REVOKED',
      'OWNERSHIP_TRANSFER',
    ]);
  });
});
