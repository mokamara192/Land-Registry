import { env } from '../src/config/env';
import {
  canCancel,
  cancelTransfer,
  getMyRecipientCode,
  isRecipientCode,
  listMyHoldings,
  listMyTransfers,
  normaliseRecipientCode,
  requestTransfer,
  resolveRecipient,
  toCitizenTransfer,
  toHolding,
  transferProblemText,
  type CitizenTransfer,
} from '../src/features/transfers/transferApi';

/**
 * Shared citizen transfer client (PR1-M9). Platform-independent; these tests run
 * without a device and prove nothing about native Android or iOS behaviour.
 */

function response(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

type FetchMock = jest.Mock<Promise<Response>, Parameters<typeof fetch>>;

function fetchReturning(body: unknown, status = 200): FetchMock {
  return jest.fn<Promise<Response>, Parameters<typeof fetch>>(async () => response(body, status));
}

const holding = {
  parcelId: '22222222-2222-4222-8222-222222222222',
  parcelRef: 'SL-WAU-000001',
  district: 'Western Area Urban',
  community: null,
  areaSqm: '612.40',
  interestType: 'FREEHOLD_SOLE',
  share: '1/1',
  ownedSince: '2026-10-20',
  ownershipSource: 'INITIAL_REGISTRATION',
  ownershipStateRef: 'osr:v1:33333333-3333-4333-8333-333333333333',
  integrityRecordLabel: 'Integrity record confirmed',
  canRequestTransfer: true,
  transferProblems: [],
  activeTransfer: null,
  notice: 'PROTOTYPE',
};

const transfer: CitizenTransfer = {
  id: '44444444-4444-4444-8444-444444444444',
  transferRef: 'TRF-2026-7K3M-9XQ2',
  parcelRef: 'SL-WAU-000001',
  direction: 'OUTGOING',
  status: 'SUBMITTED',
  statusLabel: 'Submitted - waiting for an officer',
  version: 1,
  counterpartMaskedName: 'I****** S******',
  requestedAt: '2026-10-24T10:00:00+00:00',
  effectiveDate: null,
  rejectionReason: null,
  integrityRecordLabel: 'Integrity record not yet created',
  replacementCertificateLabel: null,
  canCancel: true,
};

describe('mapping', () => {
  it('maps a holding and drops fields it does not know', () => {
    const mapped = toHolding({ ...holding, fabricTxId: 'a'.repeat(64) });
    expect(mapped).not.toBeNull();
    expect(mapped).not.toHaveProperty('fabricTxId');
    expect(mapped).not.toHaveProperty('notice');
    expect(mapped?.ownershipStateRef).toBe(holding.ownershipStateRef);
  });

  it('refuses malformed holdings and transfers', () => {
    expect(toHolding({ ...holding, canRequestTransfer: 'yes' })).toBeNull();
    expect(toHolding({ ...holding, transferProblems: [1] })).toBeNull();
    expect(toCitizenTransfer({ ...transfer, status: 'DONE' })).toBeNull();
    expect(toCitizenTransfer({ ...transfer, direction: 'SIDEWAYS' })).toBeNull();
    expect(toCitizenTransfer({ ...transfer, version: 1.5 })).toBeNull();
  });

  it('never copies officer-only data', () => {
    const mapped = toCitizenTransfer({
      ...transfer,
      internalNote: 'officer only',
      toPersonId: '55555555-5555-4555-8555-555555555555',
    });
    expect(mapped).toEqual(transfer);
  });
});

describe('recipient codes', () => {
  it('normalises and checks the shape locally (the API decides)', () => {
    expect(normaliseRecipientCode(' rcp-7k3m-9xq2-ab12 ')).toBe('RCP-7K3M-9XQ2-AB12');
    expect(isRecipientCode('rcp-7k3m-9xq2-ab12')).toBe(true);
    expect(isRecipientCode('RCP-7K3M-9XQ2-AB1I')).toBe(false);
    expect(isRecipientCode('someone@example.org')).toBe(false);
  });

  it('reads the caller code and refuses an unexpected shape', async () => {
    const ok = await getMyRecipientCode('t', fetchReturning({ recipientCode: 'RCP-7K3M-9XQ2-AB12' }));
    expect(ok).toEqual({ ok: true, status: 200, data: 'RCP-7K3M-9XQ2-AB12' });
    const bad = await getMyRecipientCode('t', fetchReturning({ recipientCode: 'x' }));
    expect(bad.ok).toBe(false);
  });

  it('resolves to a masked name only', async () => {
    const fake = fetchReturning({
      recipientCode: 'RCP-7K3M-9XQ2-AB12',
      maskedName: 'I****** S******',
      email: 'never@example.org',
    });
    const result = await resolveRecipient('rcp-7k3m-9xq2-ab12', 't', fake);
    expect(result).toEqual({
      ok: true,
      status: 200,
      data: { recipientCode: 'RCP-7K3M-9XQ2-AB12', maskedName: 'I****** S******' },
    });
    const [url, init] = fake.mock.calls[0] ?? [];
    expect(url).toBe(`${env.apiBaseUrl}/api/v1/me/transfer-recipients/resolve`);
    expect(JSON.parse(String(init?.body))).toEqual({ recipientCode: 'RCP-7K3M-9XQ2-AB12' });
  });
});

describe('requests', () => {
  it('lists holdings and transfers, failing closed on one bad item', async () => {
    const holdings = await listMyHoldings('t', fetchReturning({ items: [holding] }));
    expect(holdings.ok && holdings.data.length).toBe(1);
    const broken = await listMyTransfers('t', fetchReturning({ items: [transfer, { id: 1 }] }));
    expect(broken.ok).toBe(false);
  });

  it('submits with the given Idempotency-Key and only the contract fields', async () => {
    const fake = fetchReturning(transfer, 201);
    const draft = {
      parcelId: holding.parcelId,
      recipientCode: 'rcp-7k3m-9xq2-ab12',
      expectedOwnershipStateRef: holding.ownershipStateRef,
      notes: null,
    };
    const first = await requestTransfer(draft, 'm9-key-0001', 't', fake);
    const retry = await requestTransfer(draft, 'm9-key-0001', 't', fake);
    expect(first).toEqual({ ok: true, status: 201, data: transfer });
    expect(retry.ok).toBe(true);
    for (const call of fake.mock.calls) {
      const [, init] = call;
      expect(init?.method).toBe('POST');
      expect(init?.headers).toMatchObject({ 'Idempotency-Key': 'm9-key-0001' });
      expect(Object.keys(JSON.parse(String(init?.body))).sort()).toEqual(
        ['expectedOwnershipStateRef', 'notes', 'parcelId', 'recipientCode'].sort(),
      );
    }
  });

  it('passes the server refusal through without inventing success', async () => {
    const fake = fetchReturning(
      { error: { code: 'transfer_stale', message: 'The ownership changed.' } },
      409,
    );
    const result = await requestTransfer(
      {
        parcelId: holding.parcelId,
        recipientCode: 'RCP-7K3M-9XQ2-AB12',
        expectedOwnershipStateRef: holding.ownershipStateRef,
        notes: 'Synthetic.',
      },
      'm9-key-0002',
      't',
      fake,
    );
    expect(result).toEqual({ ok: false, status: 409, error: 'The ownership changed.' });
  });

  it('cancels with the expected version', async () => {
    const fake = fetchReturning({ ...transfer, status: 'CANCELLED', canCancel: false, version: 2 });
    const result = await cancelTransfer(transfer, 't', fake);
    expect(result.ok && result.data.status).toBe('CANCELLED');
    const [url, init] = fake.mock.calls[0] ?? [];
    expect(url).toBe(`${env.apiBaseUrl}/api/v1/me/transfers/${transfer.id}/cancel`);
    expect(JSON.parse(String(init?.body))).toEqual({ expectedVersion: 1 });
  });
});

describe('labels', () => {
  it('uses plain language for problem codes and gates cancel', () => {
    expect(transferProblemText('not_current_owner')).toBe('You are not the current owner of record.');
    expect(transferProblemText('unknown_code')).toBe('A transfer precondition is not met.');
    expect(canCancel(transfer)).toBe(true);
    expect(canCancel({ ...transfer, status: 'UNDER_REVIEW' })).toBe(false);
    expect(canCancel({ ...transfer, direction: 'INCOMING' })).toBe(false);
  });
});
