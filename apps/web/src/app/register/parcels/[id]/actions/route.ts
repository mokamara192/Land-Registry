import {
  back,
  field,
  forbiddenOrigin,
  intField,
  isSameOrigin,
  isUuid,
  postDecision,
  requirePortalSession,
} from '@/lib/officer/actions';
import { HOLDER_TYPES, RESTRICTION_BASES } from '@/lib/register/types';

const DATE = /^[0-9]{4}-[0-9]{2}-[0-9]{2}$/;
const CODE = /^[A-Z][A-Z_]{2,39}$/;

function dateField(form: FormData, name: string): string | null {
  const value = field(form, name);
  return value !== null && DATE.test(value) ? value : null;
}

/**
 * Parcel rights-register actions (PR2-M2): register / end a right, record / release a
 * restriction (RECORDED ONLY), set the landholding classification. Same-origin form
 * POST -> exactly one API call; the API enforces right:register / right:end /
 * restriction:apply / restriction:manage, the parcel's jurisdiction, the PR1 link rules
 * and the audit trail. The portal forwards only API-contract fields and redirects back
 * with an outcome CODE.
 */
export async function POST(request: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  if (!isUuid(id)) {
    return new Response('Not found.', { status: 404 });
  }
  if (!isSameOrigin(request)) {
    return forbiddenOrigin();
  }
  const page = `/register/parcels/${id}`;
  const signIn = await requirePortalSession(page);
  if (signIn !== null) {
    return signIn;
  }
  const form = await request.formData();
  const done = (outcome: { ok: true } | { ok: false; code: string }, okCode: string): Response =>
    back(page, outcome.ok ? { ok: okCode } : { error: outcome.code });

  switch (field(form, 'action')) {
    case 'REGISTER_RIGHT': {
      const rightTypeCode = field(form, 'rightTypeCode');
      const holder = field(form, 'holder');
      const match = holder === null ? null : /^([A-Z_]+):(.+)$/.exec(holder);
      const effectiveFrom = dateField(form, 'effectiveFrom');
      const holderType = match?.[1] ?? null;
      const holderId = match?.[2] ?? null;
      if (
        rightTypeCode === null ||
        !CODE.test(rightTypeCode) ||
        effectiveFrom === null ||
        holderType === null ||
        !(HOLDER_TYPES as readonly string[]).includes(holderType) ||
        holderId === null ||
        !isUuid(holderId)
      ) {
        return back(page, { error: 'invalid_form' });
      }
      const outcome = await postDecision(
        `/api/v1/parcels/${id}/land-rights`,
        {
          rightTypeCode,
          holderType,
          holderId,
          effectiveFrom,
          shareNumerator: intField(form, 'shareNumerator'),
          shareDenominator: intField(form, 'shareDenominator'),
          sourceInstrumentReference: field(form, 'sourceInstrumentReference'),
        },
        null,
      );
      return done(outcome, 'right_registered');
    }
    case 'END_RIGHT':
    case 'RELEASE_RESTRICTION': {
      const rightId = field(form, 'rightId');
      const effectiveTo = dateField(form, 'effectiveTo');
      const reason = field(form, 'reason');
      if (rightId === null || !isUuid(rightId) || effectiveTo === null || reason === null) {
        return back(page, { error: 'invalid_form' });
      }
      const release = field(form, 'action') === 'RELEASE_RESTRICTION';
      const outcome = await postDecision(
        `/api/v1/land-rights/${rightId}/${release ? 'release' : 'end'}`,
        { effectiveTo, reason },
        null,
      );
      return done(outcome, release ? 'restriction_released' : 'right_ended');
    }
    case 'RECORD_RESTRICTION': {
      const rightTypeCode = field(form, 'rightTypeCode');
      const basis = field(form, 'basis');
      const sourceAuthority = field(form, 'sourceAuthority');
      const sourceReference = field(form, 'sourceReference');
      const affectedRightId = field(form, 'affectedRightId');
      const effectiveFrom = dateField(form, 'effectiveFrom');
      const expiresOn = field(form, 'expiresOn');
      if (
        rightTypeCode === null ||
        !CODE.test(rightTypeCode) ||
        basis === null ||
        !(RESTRICTION_BASES as readonly string[]).includes(basis) ||
        sourceAuthority === null ||
        sourceReference === null ||
        effectiveFrom === null ||
        (affectedRightId !== null && !isUuid(affectedRightId)) ||
        (expiresOn !== null && !DATE.test(expiresOn))
      ) {
        return back(page, { error: 'invalid_form' });
      }
      const outcome = await postDecision(
        `/api/v1/parcels/${id}/restrictions`,
        { rightTypeCode, basis, sourceAuthority, sourceReference, affectedRightId, effectiveFrom, expiresOn },
        null,
      );
      return done(outcome, 'restriction_recorded');
    }
    case 'SET_CLASSIFICATION': {
      const classificationCode = field(form, 'classificationCode');
      const basisNote = field(form, 'reason');
      if (classificationCode === null || !CODE.test(classificationCode) || basisNote === null) {
        return back(page, { error: 'invalid_form' });
      }
      const outcome = await postDecision(
        `/api/v1/parcels/${id}/landholding-classification`,
        { classificationCode, basisNote },
        null,
      );
      return done(outcome, 'classification_set');
    }
    default:
      return back(page, { error: 'invalid_form' });
  }
}
