import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import { parseAnchorInput, stableStringify } from '../src/anchor';
import { LandRegistryContract, REGISTRATION_ANCHORED_EVENT } from '../src/landRegistryContract';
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
    assert.deepEqual(info.supportedSchemas, ['sl-dlrbvp/registration-anchor/v1']);
  });
});
