import { Linking } from 'react-native';

import { env } from '../src/config/env';
import {
  certificateForParcel,
  isOpenableVerificationUrl,
  isSafeDownloadPath,
  listMyCertificates,
  readableCertificateStatus,
  requestDownloadLink,
  toCitizenCertificate,
  type CitizenCertificate,
} from '../src/features/certificates/certificateApi';

/**
 * Shared citizen certificate client (PR1-M8). Platform-independent; these
 * tests run without a device and prove nothing about the native PDF handler.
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

const issued: CitizenCertificate = {
  id: '11111111-1111-4111-8111-111111111111',
  certificateNumber: 'SLDLR-PROTO-2026-000001',
  parcelRef: 'WAU-PRCL-000001',
  status: 'ISSUED',
  statusLabel: 'Issued',
  certificateDate: '2026-10-20',
  issuedAt: '2026-10-20T10:00:00+00:00',
  revokedAt: null,
  verificationUrl: 'http://localhost:3000/verify/SLDLR-PROTO-2026-000001',
  integrityRecordLabel: 'Integrity record confirmed',
  notice: 'PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE',
};

function certificate(overrides: Partial<CitizenCertificate>): CitizenCertificate {
  return { ...issued, ...overrides };
}

describe('listMyCertificates', () => {
  it('lists the citizen certificates through the authenticated API', async () => {
    const fake = fetchReturning({ items: [issued] });
    const result = await listMyCertificates('access-token', fake);
    expect(result).toEqual({ ok: true, status: 200, data: { items: [issued] } });
    const [url, init] = fake.mock.calls[0] ?? [];
    expect(url).toBe(`${env.apiBaseUrl}/api/v1/me/certificates`);
    expect(init?.method).toBeUndefined();
    expect(init?.headers).toMatchObject({ Authorization: 'Bearer access-token' });
  });

  it('preserves a server error message', async () => {
    const fake = fetchReturning(
      { error: { code: 'internal_error', message: 'Something went wrong.' } },
      500,
    );
    const result = await listMyCertificates('token', fake);
    expect(result).toEqual({ ok: false, status: 500, error: 'Something went wrong.' });
  });

  it('preserves 401 so the screen can ask the citizen to sign in again', async () => {
    const fake = fetchReturning({ error: { code: 'unauthenticated', message: 'Sign in.' } }, 401);
    const result = await listMyCertificates('expired-token', fake);
    expect(result.ok).toBe(false);
    expect(result.status).toBe(401);
  });

  it('fails closed on a malformed payload instead of rendering partial data', async () => {
    const fake = fetchReturning({ items: [{ ...issued, status: 'MINTED' }] });
    const result = await listMyCertificates('token', fake);
    expect(result).toEqual({
      ok: false,
      status: 200,
      error: 'The API returned an unexpected certificate list.',
    });
  });

  it('never surfaces ledger diagnostics: unknown fields are dropped by the mapper', async () => {
    const fake = fetchReturning({
      items: [
        {
          ...issued,
          fabricTxId: 'a1b2c3d4e5f6',
          txId: 'deadbeef',
          channelName: 'landregistry',
          blockNumber: 42,
          ledgerHash: 'f'.repeat(64),
        },
      ],
    });
    const result = await listMyCertificates('token', fake);
    expect(result.ok).toBe(true);
    if (result.ok) {
      const item = result.data.items[0];
      expect(item).toEqual(issued);
      expect(Object.keys(item ?? {}).sort()).toEqual(Object.keys(issued).sort());
      expect(JSON.stringify(result.data)).not.toMatch(/fabricTxId|txId|channelName|blockNumber|ledgerHash/);
    }
  });
});

describe('toCitizenCertificate', () => {
  it('rejects a non-object and a bad certificate date', () => {
    expect(toCitizenCertificate(null)).toBeNull();
    expect(toCitizenCertificate([issued])).toBeNull();
    expect(toCitizenCertificate({ ...issued, certificateDate: '20/10/2026' })).toBeNull();
  });

  it('treats an absent issue/revocation time as null', () => {
    const { issuedAt: _issuedAt, revokedAt: _revokedAt, ...rest } = issued;
    expect(toCitizenCertificate(rest)).toEqual({ ...issued, issuedAt: null, revokedAt: null });
  });
});

describe('requestDownloadLink', () => {
  const token = 'eyJjIjoiMTExMTExMTEifQ.c2lnbmF0dXJlX2hlcmU';

  it('posts without a body and returns the absolute URL on the API host', async () => {
    const fake = fetchReturning({ path: `/api/v1/certificate-downloads/${token}`, expiresInSeconds: 120 });
    const result = await requestDownloadLink(issued.id, 'access-token', fake);
    expect(result).toEqual({
      ok: true,
      status: 200,
      data: {
        url: `${env.apiBaseUrl}/api/v1/certificate-downloads/${token}`,
        expiresInSeconds: 120,
      },
    });
    const [url, init] = fake.mock.calls[0] ?? [];
    expect(url).toBe(`${env.apiBaseUrl}/api/v1/me/certificates/${issued.id}/download-link`);
    expect(init?.method).toBe('POST');
    expect(init?.body).toBeUndefined();
    expect(init?.headers).toMatchObject({ Authorization: 'Bearer access-token' });
  });

  it('encodes the certificate id into the request path', async () => {
    const fake = fetchReturning({ path: `/api/v1/certificate-downloads/${token}`, expiresInSeconds: 120 });
    await requestDownloadLink('../../admin', 'token', fake);
    expect(fake.mock.calls[0]?.[0]).toBe(
      `${env.apiBaseUrl}/api/v1/me/certificates/..%2F..%2Fadmin/download-link`,
    );
  });

  it.each([
    'https://attacker.example/api/v1/certificate-downloads/abc',
    '//attacker.example/api/v1/certificate-downloads/abc',
    '/api/v1/me/certificates/abc/pdf',
    '/api/v1/certificate-downloads/',
    '/api/v1/certificate-downloads/../me',
    '/api/v1/certificate-downloads/abc/def',
    '/api/v1/certificate-downloads/abc?redirect=https://attacker.example',
    '/api/v1/certificate-downloads/abc#x',
    '/api/v1/certificate-downloads/abc%2F..',
    '/api/v1/certificate-downloads/abc def',
    '@attacker.example/api/v1/certificate-downloads/abc',
  ])('refuses an unsafe, absolute or foreign path: %s', async (path) => {
    const fake = fetchReturning({ path, expiresInSeconds: 120 });
    const result = await requestDownloadLink(issued.id, 'token', fake);
    expect(result).toEqual({
      ok: false,
      status: 200,
      error: 'The API returned an unexpected download link. It was not opened.',
    });
  });

  it('refuses a payload without a usable expiry', async () => {
    const fake = fetchReturning({ path: `/api/v1/certificate-downloads/${token}` });
    const result = await requestDownloadLink(issued.id, 'token', fake);
    expect(result.ok).toBe(false);
  });

  it('preserves a 404 for a certificate the citizen does not hold', async () => {
    const fake = fetchReturning(
      { error: { code: 'certificate_not_found', message: 'No such certificate.' } },
      404,
    );
    const result = await requestDownloadLink(issued.id, 'token', fake);
    expect(result).toEqual({ ok: false, status: 404, error: 'No such certificate.' });
  });
});

describe('isSafeDownloadPath and isOpenableVerificationUrl', () => {
  it('accepts only the signed download route with a URL-safe token', () => {
    expect(isSafeDownloadPath('/api/v1/certificate-downloads/abc-DEF_123.sig~x')).toBe(true);
    expect(isSafeDownloadPath('/api/v1/certificate-downloads/.')).toBe(false);
    expect(isSafeDownloadPath(`/api/v1/certificate-downloads/${'a'.repeat(513)}`)).toBe(false);
  });

  it('opens the verification page only for http(s) URLs', () => {
    expect(isOpenableVerificationUrl('https://verify.example/v/1')).toBe(true);
    expect(isOpenableVerificationUrl('http://localhost:3000/verify/1')).toBe(true);
    expect(isOpenableVerificationUrl('javascript:alert(1)')).toBe(false);
    expect(isOpenableVerificationUrl('file:///etc/hosts')).toBe(false);
    expect(isOpenableVerificationUrl('intent://x#Intent;end')).toBe(false);
  });
});

describe('certificateForParcel', () => {
  it('returns null when no certificate belongs to the parcel', () => {
    expect(certificateForParcel([], 'WAU-PRCL-000001')).toBeNull();
    expect(certificateForParcel([certificate({ parcelRef: 'OTHER' })], 'WAU-PRCL-000001')).toBeNull();
  });

  it('prefers the ISSUED certificate over a more recent revoked or superseded one', () => {
    const revoked = certificate({
      id: 'revoked',
      status: 'REVOKED',
      certificateDate: '2026-10-22',
      issuedAt: '2026-10-22T10:00:00+00:00',
      revokedAt: '2026-10-23T10:00:00+00:00',
    });
    const superseded = certificate({ id: 'superseded', status: 'SUPERSEDED', certificateDate: '2026-10-21', issuedAt: '2026-10-21T10:00:00+00:00' });
    expect(certificateForParcel([revoked, superseded, issued], issued.parcelRef)?.id).toBe(issued.id);
  });

  it('falls back to the most recent certificate when none is ISSUED', () => {
    const older = certificate({ id: 'older', status: 'SUPERSEDED', certificateDate: '2026-10-01', issuedAt: '2026-10-01T10:00:00+00:00' });
    const newer = certificate({ id: 'newer', status: 'REVOKED', certificateDate: '2026-10-05', issuedAt: '2026-10-05T10:00:00+00:00' });
    expect(certificateForParcel([older, newer], issued.parcelRef)?.id).toBe('newer');
    expect(certificateForParcel([newer, older], issued.parcelRef)?.id).toBe('newer');
  });

  it('ignores certificates of other parcels', () => {
    const other = certificate({ id: 'other', parcelRef: 'WAR-PRCL-000009' });
    expect(certificateForParcel([other, issued], issued.parcelRef)?.id).toBe(issued.id);
  });
});

describe('readableCertificateStatus', () => {
  it('uses plain-language labels', () => {
    expect(readableCertificateStatus('ISSUED')).toBe('Issued — verifiable');
    expect(readableCertificateStatus('REVOKED')).toBe('Revoked — no longer valid');
    expect(readableCertificateStatus('SUPERSEDED')).toBe('Superseded by a newer certificate');
    expect(readableCertificateStatus('PREPARING')).toBe('Not yet issued');
    expect(readableCertificateStatus('PENDING_ANCHOR')).toBe('Not yet issued');
    expect(readableCertificateStatus('FAILED')).toBe('Not yet issued');
  });
});

describe('platform boundary', () => {
  it('never opens a URL itself: Linking stays in the screen', async () => {
    const openURL = jest.spyOn(Linking, 'openURL');
    await listMyCertificates('token', fetchReturning({ items: [issued] }));
    await requestDownloadLink(
      issued.id,
      'token',
      fetchReturning({ path: '/api/v1/certificate-downloads/abc.def', expiresInSeconds: 120 }),
    );
    expect(openURL).not.toHaveBeenCalled();
    openURL.mockRestore();
  });
});
