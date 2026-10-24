import {
  createApplication,
  isCitizenEditable,
  listApplications,
  readableStatus,
  saveApplication,
  submitApplication,
} from '../src/features/applications/applicationApi';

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

const application = {
  id: 'application-id',
  referenceNo: 'APP-2026-000001',
  status: 'DRAFT',
  version: 1,
  districtCode: null,
  communityCode: null,
  applicantName: null,
  contactEmail: null,
  contactPhone: null,
  propertyDescription: null,
  approximateLocation: null,
  proposedLandUse: null,
  proposedTenureType: null,
  acquisitionBasis: null,
  neighbourDescriptions: null,
  supportingNotes: null,
  submittedAt: null,
  documents: [],
  submissionRequirements: {
    complete: false,
    missingFields: ['applicantName'],
    missingDocumentTypes: ['PROOF_OF_CLAIM'],
    provisionalGeometryValid: null,
  },
};

describe('citizen application API client', () => {
  it('creates a draft without a client owner identity', async () => {
    const fake = fetchReturning(application, 201);
    const result = await createApplication('access-token', fake);
    expect(result).toEqual({ ok: true, status: 201, data: application });
    const [url, init] = fake.mock.calls[0] ?? [];
    expect(url).toContain('/api/v1/applications');
    expect(init?.method).toBe('POST');
    expect(init?.headers).toMatchObject({ Authorization: 'Bearer access-token' });
    expect(init?.body).toBeUndefined();
  });

  it('lists applications through the authenticated API', async () => {
    const fake = fetchReturning({ items: [application], page: 1, pageSize: 20, total: 1 });
    const result = await listApplications('token', 2, 20, fake);
    expect(result.ok).toBe(true);
    expect(fake.mock.calls[0]?.[0]).toContain('/api/v1/applications?page=2&pageSize=20');
  });

  it('sends the optimistic concurrency version when saving', async () => {
    const fake = fetchReturning({ ...application, version: 2 });
    await saveApplication(
      application.id,
      { expectedVersion: 1, propertyDescription: 'Synthetic proposed land.' },
      'token',
      fake,
    );
    const init = fake.mock.calls[0]?.[1];
    expect(init?.method).toBe('PATCH');
    expect(init?.headers).toMatchObject({ 'Content-Type': 'application/json' });
    expect(JSON.parse(String(init?.body))).toEqual({
      expectedVersion: 1,
      propertyDescription: 'Synthetic proposed land.',
    });
  });

  it('sends the idempotency key exactly on submission', async () => {
    const fake = fetchReturning({ ...application, status: 'SUBMITTED', version: 2 });
    await submitApplication(application.id, 1, 'retry-key', 'token', fake);
    const init = fake.mock.calls[0]?.[1];
    expect(init?.method).toBe('POST');
    expect(init?.headers).toMatchObject({ 'Idempotency-Key': 'retry-key' });
    expect(JSON.parse(String(init?.body))).toEqual({ expectedVersion: 1 });
  });

  it('preserves a server concurrency error for clear citizen feedback', async () => {
    const fake = fetchReturning(
      { error: { code: 'application_version_conflict', message: 'Refresh it first.' } },
      409,
    );
    const result = await saveApplication(application.id, { expectedVersion: 1 }, 'token', fake);
    expect(result).toEqual({ ok: false, status: 409, error: 'Refresh it first.' });
  });

  it('uses clear citizen-facing status labels', () => {
    expect(readableStatus('DRAFT')).toBe('Draft');
    expect(readableStatus('READY_FOR_SUBMISSION')).toBe('Ready to submit');
    expect(readableStatus('SUBMITTED')).toBe('Submitted');
    expect(readableStatus('UNDER_REVIEW')).toBe('Under review');
    expect(readableStatus('SURVEY_CORRECTION_REQUESTED')).toBe('Survey correction required');
    expect(readableStatus('SURVEY_ACCEPTED')).toBe('Survey accepted');
    expect(readableStatus('REGISTERED')).toBe('Registered (prototype record)');
    expect(readableStatus('REJECTED')).toBe('Rejected');
  });

  it('allows citizen editing only in the explicit draft states', () => {
    expect(isCitizenEditable('DRAFT')).toBe(true);
    expect(isCitizenEditable('READY_FOR_SUBMISSION')).toBe(true);
    for (const status of [
      'SUBMITTED',
      'UNDER_REVIEW',
      'SURVEY_CORRECTION_REQUESTED',
      'SURVEY_ACCEPTED',
      'REGISTERED',
      'REJECTED',
    ] as const) {
      expect(isCitizenEditable(status)).toBe(false);
    }
  });
});


describe('draft patch semantics', () => {
  it('preserves an explicit null so a cleared draft field reaches the API', async () => {
    const fake = fetchReturning({ ...application, version: 2 });
    await saveApplication(application.id, { expectedVersion: 1, communityCode: null }, 'token', fake);
    const init = fake.mock.calls[0]?.[1];
    expect(JSON.parse(String(init?.body))).toEqual({ expectedVersion: 1, communityCode: null });
  });
});
