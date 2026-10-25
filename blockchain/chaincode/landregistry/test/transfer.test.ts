/**
 * PR1-M9 ownership transfer anchoring (landregistry 1.2.0).
 *
 * Unit tests on the in-memory FakeLedger. Real-network behaviour (endorsement by
 * both organisations, ordering, commit status) is covered by
 * apps/api/tests/integration/test_m9_fabric_transfers.py.
 */
import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import { TRANSFER_INPUT_FIELDS, parseTransferInput } from '../src/transfer';
import { LandRegistryContract, OWNERSHIP_TRANSFERRED_EVENT } from '../src/landRegistryContract';
import { FakeLedger } from './fakeLedger';

const contract = new LandRegistryContract();

const REG = '7d1f0f3e-1b2c-4d5e-8f90-a1b2c3d4e5f6';
const PARCEL = '11111111-2222-4333-8444-555555555555';
const OTHER_PARCEL = '99999999-2222-4333-8444-555555555555';
const T1 = 'aaaaaaaa-1111-4111-8111-111111111111';
const T2 = 'bbbbbbbb-2222-4222-8222-222222222222';
const T3 = 'cccccccc-3333-4333-8333-333333333333';
const CERT = '22222222-3333-4444-8555-666666666666';
const CERT2 = '33333333-4444-4555-8666-777777777777';
const DECISION = 'dddddddd-4444-4444-8444-444444444444';
const H1 = 'a'.repeat(64);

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
    geometryHash: 'b'.repeat(64),
    ownershipStateHash: 'c'.repeat(64),
    registeredAt: '2026-10-24T08:00:00.123456Z',
    ...overrides,
  });
}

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
    pdfSha256: 'd'.repeat(64),
    snapshotSha256: 'e'.repeat(64),
    templateVersion: 'pr1-certificate-v1',
    issuanceContext: 'INITIAL_REGISTRATION',
    generatedAt: '2026-10-24T08:30:00.123456Z',
    ...overrides,
  });
}

function transfer(
  overrides: Record<string, unknown> = {},
  id: string = T1,
  previous: string = `osr:v1:${REG}`,
): string {
  return JSON.stringify({
    transferSchema: 'sl-dlrbvp/transfer-anchor/v1',
    transferKey: `xfer:v1:${id}`,
    eventType: 'OWNERSHIP_TRANSFER',
    transferId: id,
    parcelId: PARCEL,
    parcelRef: 'SL-WAU-996005',
    registrationAnchorKey: `reg:v1:${REG}`,
    registrationPayloadHash: H1,
    previousOwnershipStateRef: previous,
    newOwnershipStateRef: `osr:v1:${id}`,
    previousCertificateKey: `cert:v1:${CERT}`,
    decisionRef: DECISION,
    ownershipStateHash: '1'.repeat(64),
    payloadHash: '2'.repeat(64),
    approvedAt: '2026-10-25T10:00:00.000001Z',
    ...overrides,
  });
}

async function expectCode(promise: Promise<unknown>, code: string): Promise<void> {
  await assert.rejects(promise, (err: Error) => {
    assert.match(err.message, new RegExp(`^${code}:`));
    return true;
  });
}

/** Registration anchor (tx0001) + certificate CERT issued (tx0002). */
async function issuedLedger(): Promise<FakeLedger> {
  const ledger = new FakeLedger();
  await ledger.invoke('NLAMSP', (ctx) => contract.AnchorRegistration(ctx, anchor()));
  await ledger.invoke('NLAMSP', (ctx) => contract.IssueCertificate(ctx, certificate()));
  return ledger;
}

const TRANSFER_RECORD_KEYS = [...TRANSFER_INPUT_FIELDS, 'docType', 'submitterMspId', 'txId', 'txTimestamp'].sort();

describe('AnchorOwnershipTransfer', () => {
  it('records a transfer, supersedes the certificate and emits a privacy-safe event', async () => {
    const ledger = await issuedLedger();
    const result = JSON.parse(
      await ledger.invoke('NLAMSP', (ctx) => contract.AnchorOwnershipTransfer(ctx, transfer())),
    );
    assert.equal(result.status, 'ANCHORED');
    assert.equal(result.transfer.txId, 'tx0003');
    assert.equal(result.transfer.docType, 'ownershipTransfer');
    assert.deepEqual(Object.keys(result.transfer).sort(), TRANSFER_RECORD_KEYS);
    const event = ledger.events[ledger.events.length - 1];
    assert.equal(event.name, OWNERSHIP_TRANSFERRED_EVENT);
    assert.deepEqual(Object.keys(JSON.parse(event.payload)).sort(), [
      'newOwnershipStateRef',
      'parcelRef',
      'payloadHash',
      'previousOwnershipStateRef',
      'transferKey',
      'transferSchema',
    ]);
    const cert = JSON.parse(
      await ledger.invoke('DLAMSP', (ctx) => contract.GetCertificate(ctx, `cert:v1:${CERT}`)),
    );
    assert.equal(cert.status, 'SUPERSEDED');
    assert.equal(cert.supersession.transferKey, `xfer:v1:${T1}`);
    assert.equal(cert.revocation, null);
    // The original issuance record is untouched and still has exactly one write.
    assert.equal(cert.certificate.txId, 'tx0002');
  });

  it('treats an exact retry as a no-op replay (one logical transfer)', async () => {
    const ledger = await issuedLedger();
    await ledger.invoke('NLAMSP', (ctx) => contract.AnchorOwnershipTransfer(ctx, transfer()));
    const before = ledger.dump();
    const events = ledger.events.length;
    const replay = JSON.parse(
      await ledger.invoke('NLAMSP', (ctx) => contract.AnchorOwnershipTransfer(ctx, transfer())),
    );
    assert.equal(replay.status, 'ALREADY_ANCHORED');
    assert.equal(replay.transfer.txId, 'tx0003', 'replay returns the ORIGINAL transaction');
    assert.equal(ledger.dump(), before);
    assert.equal(ledger.events.length, events);
  });

  it('refuses the same key with different content (never overwritten)', async () => {
    const ledger = await issuedLedger();
    await ledger.invoke('NLAMSP', (ctx) => contract.AnchorOwnershipTransfer(ctx, transfer()));
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) =>
        contract.AnchorOwnershipTransfer(ctx, transfer({ payloadHash: '3'.repeat(64) })),
      ),
      'SL_TRANSFER_CONFLICT',
    );
  });

  it('refuses a second transfer of the same ownership state (stale previous owner)', async () => {
    const ledger = await issuedLedger();
    await ledger.invoke('NLAMSP', (ctx) => contract.AnchorOwnershipTransfer(ctx, transfer()));
    const before = ledger.dump();
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) =>
        contract.AnchorOwnershipTransfer(ctx, transfer({ previousCertificateKey: '' }, T2)),
      ),
      'SL_TRANSFER_STALE',
    );
    assert.equal(ledger.dump(), before);
  });

  it('refuses an unknown previous ownership state', async () => {
    const ledger = await issuedLedger();
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) =>
        contract.AnchorOwnershipTransfer(ctx, transfer({}, T1, `osr:v1:${T3}`)),
      ),
      'SL_TRANSFER_STALE',
    );
  });

  it('chains transfers: the next transfer starts from the state the previous one created', async () => {
    const ledger = await issuedLedger();
    await ledger.invoke('NLAMSP', (ctx) => contract.AnchorOwnershipTransfer(ctx, transfer()));
    const second = JSON.parse(
      await ledger.invoke('NLAMSP', (ctx) =>
        contract.AnchorOwnershipTransfer(
          ctx,
          transfer({ previousCertificateKey: '' }, T2, `osr:v1:${T1}`),
        ),
      ),
    );
    assert.equal(second.status, 'ANCHORED');
    const chain = JSON.parse(
      await ledger.invoke('DLAMSP', (ctx) => contract.GetParcelOwnershipChain(ctx, PARCEL)),
    );
    assert.equal(chain.registrationOwnershipStateRef, `osr:v1:${REG}`);
    assert.deepEqual(
      chain.transfers.map((t: { transferKey: string }) => t.transferKey),
      [`xfer:v1:${T1}`, `xfer:v1:${T2}`],
    );
    assert.equal(chain.currentOwnershipStateRef, `osr:v1:${T2}`);
    // The first transfer's record is still exactly as written (history preserved).
    const first = JSON.parse(
      await ledger.invoke('DLAMSP', (ctx) => contract.GetOwnershipTransfer(ctx, `xfer:v1:${T1}`)),
    );
    assert.equal(first.transfer.txId, 'tx0003');
    assert.equal(first.keyHistory.length, 1);
  });

  it('checks the registration anchor and the previous certificate', async () => {
    const ledger = await issuedLedger();
    for (const [overrides, code] of [
      [{ registrationAnchorKey: `reg:v1:${T3}` }, 'SL_REGISTRATION_ANCHOR_MISSING'],
      [{ registrationPayloadHash: '9'.repeat(64) }, 'SL_REGISTRATION_ANCHOR_MISMATCH'],
      [{ parcelId: OTHER_PARCEL }, 'SL_REGISTRATION_ANCHOR_MISMATCH'],
      [{ previousCertificateKey: `cert:v1:${CERT2}` }, 'SL_TRANSFER_CERTIFICATE_INVALID'],
    ] as const) {
      await expectCode(
        ledger.invoke('NLAMSP', (ctx) => contract.AnchorOwnershipTransfer(ctx, transfer(overrides))),
        code,
      );
    }
  });

  it('refuses to supersede a revoked certificate', async () => {
    const ledger = await issuedLedger();
    await ledger.invoke('NLAMSP', (ctx) =>
      contract.RevokeCertificate(
        ctx,
        JSON.stringify({
          certificateSchema: 'sl-dlrbvp/certificate-anchor/v1',
          certificateKey: `cert:v1:${CERT}`,
          eventType: 'CERTIFICATE_REVOKED',
          certificateId: CERT,
          revocationRef: T3,
          reasonCode: 'SYNTHETIC_TEST',
          reasonSha256: 'f'.repeat(64),
          revokedAt: '2026-10-25T08:00:00.000001Z',
        }),
      ),
    );
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) => contract.AnchorOwnershipTransfer(ctx, transfer())),
      'SL_TRANSFER_CERTIFICATE_INVALID',
    );
    const ok = JSON.parse(
      await ledger.invoke('NLAMSP', (ctx) =>
        contract.AnchorOwnershipTransfer(ctx, transfer({ previousCertificateKey: '' })),
      ),
    );
    assert.equal(ok.status, 'ANCHORED');
  });

  for (const [field, value] of [
    ['transferKey', `xfer:v1:${T2}`],
    ['transferKey', `cert:v1:${T1}`],
    ['transferId', 'not-a-uuid'],
    ['parcelRef', 'Aminata Kamara'],
    ['previousOwnershipStateRef', `reg:v1:${REG}`],
    ['newOwnershipStateRef', `osr:v1:${T2}`],
    ['previousCertificateKey', 'certificate'],
    ['decisionRef', 'Officer Fatmata'],
    ['ownershipStateHash', 'A'.repeat(64)],
    ['payloadHash', 'a'.repeat(63)],
    ['approvedAt', '2026-10-25 10:00:00'],
    ['approvedAt', '2026-10-25T10:00:00.000Z'],
    ['eventType', 'INHERITANCE'],
  ] as const) {
    it(`rejects malformed ${field}=${JSON.stringify(value).slice(0, 24)}`, async () => {
      const ledger = await issuedLedger();
      const before = ledger.dump();
      await expectCode(
        ledger.invoke('NLAMSP', (ctx) =>
          contract.AnchorOwnershipTransfer(ctx, transfer({ [field]: value })),
        ),
        'SL_VALIDATION',
      );
      assert.equal(ledger.dump(), before);
    });
  }

  it('rejects an unsupported schema and a self-referencing state', async () => {
    const ledger = await issuedLedger();
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) =>
        contract.AnchorOwnershipTransfer(ctx, transfer({ transferSchema: 'sl-dlrbvp/transfer-anchor/v2' })),
      ),
      'SL_SCHEMA_UNSUPPORTED',
    );
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) =>
        contract.AnchorOwnershipTransfer(ctx, transfer({}, T1, `osr:v1:${T1}`)),
      ),
      'SL_VALIDATION',
    );
  });

  it('rejects unknown fields so personal data cannot be added under a new key', async () => {
    const ledger = await issuedLedger();
    for (const extra of [
      { transfereeName: 'Synthetic Buyer' },
      { nationalId: 'SL-0000' },
      { notes: 'cash sale' },
    ]) {
      await expectCode(
        ledger.invoke('NLAMSP', (ctx) =>
          contract.AnchorOwnershipTransfer(ctx, JSON.stringify({ ...JSON.parse(transfer()), ...extra })),
        ),
        'SL_VALIDATION',
      );
    }
  });

  it('lets only the NLA identity write; both organisations may read', async () => {
    const ledger = await issuedLedger();
    await expectCode(
      ledger.invoke('DLAMSP', (ctx) => contract.AnchorOwnershipTransfer(ctx, transfer())),
      'SL_ACCESS_DENIED',
    );
    await ledger.invoke('NLAMSP', (ctx) => contract.AnchorOwnershipTransfer(ctx, transfer()));
    for (const msp of ['NLAMSP', 'DLAMSP']) {
      const got = JSON.parse(
        await ledger.invoke(msp, (ctx) => contract.GetOwnershipTransfer(ctx, `xfer:v1:${T1}`)),
      );
      assert.equal(got.found, true);
    }
    await expectCode(
      ledger.invoke('OtherMSP', (ctx) => contract.GetOwnershipTransfer(ctx, `xfer:v1:${T1}`)),
      'SL_ACCESS_DENIED',
    );
  });

  it('verifies a transfer commitment read-only', async () => {
    const ledger = await issuedLedger();
    await ledger.invoke('NLAMSP', (ctx) => contract.AnchorOwnershipTransfer(ctx, transfer()));
    const before = ledger.dump();
    const match = JSON.parse(
      await ledger.invoke('DLAMSP', (ctx) =>
        contract.VerifyOwnershipTransfer(ctx, `xfer:v1:${T1}`, '2'.repeat(64)),
      ),
    );
    const mismatch = JSON.parse(
      await ledger.invoke('DLAMSP', (ctx) =>
        contract.VerifyOwnershipTransfer(ctx, `xfer:v1:${T1}`, '4'.repeat(64)),
      ),
    );
    const missing = JSON.parse(
      await ledger.invoke('DLAMSP', (ctx) =>
        contract.VerifyOwnershipTransfer(ctx, `xfer:v1:${T2}`, '2'.repeat(64)),
      ),
    );
    assert.equal(match.match, true);
    assert.equal(mismatch.match, false);
    assert.deepEqual(missing, { transferKey: `xfer:v1:${T2}`, found: false, match: false });
    assert.equal(ledger.dump(), before);
  });

  it('keeps no personal data in state or events', async () => {
    const ledger = await issuedLedger();
    await ledger.invoke('NLAMSP', (ctx) => contract.AnchorOwnershipTransfer(ctx, transfer()));
    const everything = `${ledger.dump()}\n${ledger.events.map((e) => e.payload).join('\n')}`;
    for (const forbidden of ['Aminata', 'Ibrahim', '@', '+232', 'certificates/', 'nationalId']) {
      assert.ok(!everything.includes(forbidden), forbidden);
    }
  });

  it('parses the documented transfer contract', () => {
    assert.equal(parseTransferInput(transfer()).transferKey, `xfer:v1:${T1}`);
    assert.equal(TRANSFER_INPUT_FIELDS.length, 15);
  });
});

describe('IssueCertificate after a transfer (1.2.0)', () => {
  it('issues the replacement for the new state; the superseded certificate is inactive', async () => {
    const ledger = await issuedLedger();
    // Before the transfer a second certificate is refused: CERT is active.
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) => contract.IssueCertificate(ctx, certificate({}, CERT2))),
      'SL_PARCEL_CERTIFICATE_ACTIVE',
    );
    await ledger.invoke('NLAMSP', (ctx) => contract.AnchorOwnershipTransfer(ctx, transfer()));
    const replacement = JSON.parse(
      await ledger.invoke('NLAMSP', (ctx) =>
        contract.IssueCertificate(
          ctx,
          certificate(
            {
              certificateNumber: 'SLP-2026-AAAA-BBBB',
              ownershipStateRef: `osr:v1:${T1}`,
              issuanceContext: 'TRANSFER',
              templateVersion: 'pr1-certificate-v2',
            },
            CERT2,
          ),
        ),
      ),
    );
    assert.equal(replacement.status, 'ISSUED');
    const old = JSON.parse(
      await ledger.invoke('NLAMSP', (ctx) => contract.VerifyCertificate(ctx, `cert:v1:${CERT}`, 'd'.repeat(64))),
    );
    assert.equal(old.status, 'SUPERSEDED');
    assert.equal(old.superseded, true);
    assert.equal(old.match, true, 'the superseded PDF hash still verifies byte-for-byte');
  });

  it('refuses a certificate for a state that is not current', async () => {
    const ledger = await issuedLedger();
    // TRANSFER context for a state no transfer created.
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) =>
        contract.IssueCertificate(
          ctx,
          certificate({ ownershipStateRef: `osr:v1:${T1}`, issuanceContext: 'TRANSFER' }, CERT2),
        ),
      ),
      'SL_CERTIFICATE_STATE_NOT_CURRENT',
    );
    await ledger.invoke('NLAMSP', (ctx) => contract.AnchorOwnershipTransfer(ctx, transfer()));
    // The registration state has been transferred: no new certificate may describe it.
    await expectCode(
      ledger.invoke('NLAMSP', (ctx) => contract.IssueCertificate(ctx, certificate({}, CERT2))),
      'SL_CERTIFICATE_STATE_NOT_CURRENT',
    );
  });

  it('keeps M8 behaviour: the registration certificate issues as before', async () => {
    const ledger = await issuedLedger();
    const got = JSON.parse(
      await ledger.invoke('DLAMSP', (ctx) => contract.GetCertificate(ctx, `cert:v1:${CERT}`)),
    );
    assert.equal(got.status, 'ISSUED');
    assert.equal(got.supersession, null);
  });
});
