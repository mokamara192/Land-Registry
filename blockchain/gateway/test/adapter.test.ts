import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import { GRPC, classify, sanitise } from '../src/classify';
import {
  EVALUATE_FUNCTIONS,
  FUNCTION_ARG_COUNTS,
  SUBMIT_FUNCTIONS,
  tokenMatches,
  validateCall,
} from '../src/server';

describe('classify', () => {
  it('maps chaincode codes to permanent, not-submitted failures', () => {
    for (const [code, expected] of [
      ['SL_VALIDATION', 'CHAINCODE_VALIDATION'],
      ['SL_SCHEMA_UNSUPPORTED', 'CHAINCODE_VALIDATION'],
      ['SL_ANCHOR_CONFLICT', 'ANCHOR_CONFLICT'],
      ['SL_PARCEL_ALREADY_ANCHORED', 'ANCHOR_CONFLICT'],
      ['SL_ACCESS_DENIED', 'AUTHORIZATION_FAILURE'],
    ] as const) {
      const c = classify({
        phase: 'ENDORSE',
        grpcCode: GRPC.ABORTED,
        messages: ['failed to endorse', `NLAMSP@peer0: chaincode response 500, ${code}: detail`],
      });
      assert.equal(c.classification, expected, code);
      assert.equal(c.retryable, false);
      assert.equal(c.submitted, 'NO');
      assert.equal(c.chaincodeCode, code);
    }
  });

  it('treats a lost commit status as an unknown outcome that must be reconciled', () => {
    const c = classify({ phase: 'COMMIT_STATUS', grpcCode: GRPC.UNAVAILABLE, messages: ['lost'], transactionId: 'f'.repeat(64) });
    assert.equal(c.classification, 'UNKNOWN_OUTCOME');
    assert.equal(c.submitted, 'UNKNOWN');
    assert.equal(c.retryable, true);
    assert.equal(c.transactionId, 'f'.repeat(64));
  });

  it('distinguishes orderer outage during submit (outcome unknown)', () => {
    const c = classify({ phase: 'SUBMIT', grpcCode: GRPC.UNAVAILABLE, messages: ['orderer down'] });
    assert.equal(c.classification, 'ORDERER_UNAVAILABLE');
    assert.equal(c.submitted, 'UNKNOWN');
  });

  it('classifies peer outage, endorsement shortfall, timeouts and auth during endorsement', () => {
    assert.equal(classify({ phase: 'ENDORSE', grpcCode: GRPC.UNAVAILABLE, messages: ['connection refused'] }).classification, 'PEER_UNAVAILABLE');
    assert.equal(classify({ phase: 'ENDORSE', grpcCode: GRPC.UNAVAILABLE, messages: ['failed to collect enough endorsements'] }).classification, 'ENDORSEMENT_FAILURE');
    assert.equal(classify({ phase: 'ENDORSE', grpcCode: GRPC.DEADLINE_EXCEEDED, messages: ['deadline'] }).classification, 'TIMEOUT_NOT_SUBMITTED');
    assert.equal(classify({ phase: 'ENDORSE', grpcCode: GRPC.PERMISSION_DENIED, messages: ['denied'] }).classification, 'AUTHORIZATION_FAILURE');
    assert.equal(classify({ phase: 'ENDORSE', grpcCode: GRPC.INVALID_ARGUMENT, messages: ['bad'] }).classification, 'INVALID_PROPOSAL');
  });

  it('retries MVCC conflicts but not other invalid commits', () => {
    assert.equal(classify({ phase: 'COMMIT', validationCode: 11, messages: [] }).classification, 'MVCC_CONFLICT');
    assert.equal(classify({ phase: 'COMMIT', validationCode: 11, messages: [] }).retryable, true);
    const other = classify({ phase: 'COMMIT', validationCode: 10, messages: [] });
    assert.equal(other.classification, 'COMMIT_INVALID');
    assert.equal(other.retryable, false);
  });

  it('bounds and strips detail text', () => {
    assert.ok(sanitise('x'.repeat(1000)).length <= 300);
    assert.equal(sanitise('-----BEGIN CERTIFICATE-----\nabc\n-----END CERTIFICATE----- tail'), '[pem] tail');
  });
});

describe('adapter request guards', () => {
  it('requires the exact bearer token', () => {
    const token = 't'.repeat(32);
    assert.equal(tokenMatches(token, `Bearer ${token}`), true);
    assert.equal(tokenMatches(token, `Bearer ${token}x`), false);
    assert.equal(tokenMatches(token, token), false);
    assert.equal(tokenMatches(token, undefined), false);
  });

  it('only allows the listed functions with bounded string arguments', () => {
    assert.deepEqual(validateCall({ function: 'AnchorRegistration', args: ['{}'] }, SUBMIT_FUNCTIONS), {
      fn: 'AnchorRegistration',
      args: ['{}'],
    });
    assert.equal(typeof validateCall({ function: 'GetRegistrationAnchor', args: [] }, SUBMIT_FUNCTIONS), 'string');
    assert.equal(typeof validateCall({ function: 'AnchorRegistration', args: [] }, EVALUATE_FUNCTIONS), 'string');
    assert.equal(typeof validateCall({ function: 'ListAnchors', args: [1] }, EVALUATE_FUNCTIONS), 'string');
    assert.equal(typeof validateCall({ function: 'ListAnchors', args: ['x'.repeat(5000)] }, EVALUATE_FUNCTIONS), 'string');
    assert.equal(typeof validateCall([], EVALUATE_FUNCTIONS), 'string');
  });

  it('allows the PR1-M8 certificate functions on the right endpoint only', () => {
    for (const fn of ['IssueCertificate', 'RevokeCertificate']) {
      assert.deepEqual(validateCall({ function: fn, args: ['{}'] }, SUBMIT_FUNCTIONS), { fn, args: ['{}'] });
      assert.equal(typeof validateCall({ function: fn, args: ['{}'] }, EVALUATE_FUNCTIONS), 'string', fn);
    }
    for (const [fn, args] of [
      ['GetCertificate', ['cert:v1:x']],
      ['VerifyCertificate', ['cert:v1:x', 'a'.repeat(64)]],
      ['GetCertificateHistory', ['cert:v1:x']],
      ['ListCertificates', ['10', '']],
    ] as const) {
      assert.deepEqual(validateCall({ function: fn, args: [...args] }, EVALUATE_FUNCTIONS), { fn, args: [...args] });
      assert.equal(typeof validateCall({ function: fn, args: [...args] }, SUBMIT_FUNCTIONS), 'string', fn);
    }
    // No update or delete function exists on either endpoint.
    for (const fn of ['UpdateCertificate', 'DeleteCertificate', 'DeleteAnchor', 'PutState']) {
      assert.equal(typeof validateCall({ function: fn, args: [] }, SUBMIT_FUNCTIONS), 'string', fn);
      assert.equal(typeof validateCall({ function: fn, args: [] }, EVALUATE_FUNCTIONS), 'string', fn);
    }
  });

  it('enforces the exact argument count of every allow-listed function', () => {
    for (const fn of [...SUBMIT_FUNCTIONS, ...EVALUATE_FUNCTIONS]) {
      assert.ok(fn in FUNCTION_ARG_COUNTS, `${fn} has a declared argument count`);
    }
    assert.deepEqual(
      { ...FUNCTION_ARG_COUNTS },
      {
        AnchorRegistration: 1,
        IssueCertificate: 1,
        RevokeCertificate: 1,
        GetContractInfo: 0,
        GetRegistrationAnchor: 1,
        VerifyRegistration: 2,
        GetParcelHistory: 1,
        ListAnchors: 2,
        GetCertificate: 1,
        VerifyCertificate: 2,
        GetCertificateHistory: 1,
        ListCertificates: 2,
        AnchorOwnershipTransfer: 1,
        GetOwnershipTransfer: 1,
        VerifyOwnershipTransfer: 2,
        GetParcelOwnershipChain: 1,
      },
    );
    assert.equal(typeof validateCall({ function: 'IssueCertificate', args: [] }, SUBMIT_FUNCTIONS), 'string');
    assert.equal(typeof validateCall({ function: 'RevokeCertificate', args: ['{}', '{}'] }, SUBMIT_FUNCTIONS), 'string');
    assert.equal(typeof validateCall({ function: 'VerifyCertificate', args: ['cert:v1:x'] }, EVALUATE_FUNCTIONS), 'string');
    assert.equal(typeof validateCall({ function: 'ListCertificates', args: ['10'] }, EVALUATE_FUNCTIONS), 'string');
    assert.equal(typeof validateCall({ function: 'GetContractInfo', args: ['x'] }, EVALUATE_FUNCTIONS), 'string');
    assert.deepEqual(validateCall({ function: 'GetContractInfo', args: [] }, EVALUATE_FUNCTIONS), {
      fn: 'GetContractInfo',
      args: [],
    });
    assert.deepEqual(validateCall({ function: 'ListAnchors', args: ['10', ''] }, EVALUATE_FUNCTIONS), {
      fn: 'ListAnchors',
      args: ['10', ''],
    });
  });
});

describe('classify (PR1-M8 certificate codes)', () => {
  it('maps certificate chaincode codes to permanent, not-submitted failures', () => {
    for (const [code, expected] of [
      ['SL_CERTIFICATE_CONFLICT', 'ANCHOR_CONFLICT'],
      ['SL_PARCEL_CERTIFICATE_ACTIVE', 'ANCHOR_CONFLICT'],
      ['SL_CERTIFICATE_NOT_FOUND', 'CHAINCODE_VALIDATION'],
      ['SL_REGISTRATION_ANCHOR_MISSING', 'CHAINCODE_VALIDATION'],
      ['SL_REGISTRATION_ANCHOR_MISMATCH', 'CHAINCODE_VALIDATION'],
    ] as const) {
      const c = classify({
        phase: 'ENDORSE',
        grpcCode: GRPC.ABORTED,
        messages: ['failed to endorse', `NLAMSP@peer0: chaincode response 500, ${code}: detail`],
      });
      assert.equal(c.classification, expected, code);
      assert.equal(c.retryable, false, code);
      assert.equal(c.submitted, 'NO', code);
      assert.equal(c.chaincodeCode, code);
    }
  });

  it('keeps classifying an unknown SL_ code by transport facts, not as a chaincode code', () => {
    const c = classify({ phase: 'ENDORSE', grpcCode: GRPC.UNAVAILABLE, messages: ['SL_SOMETHING_NEW: x'] });
    assert.equal(c.chaincodeCode, null);
    assert.equal(c.classification, 'PEER_UNAVAILABLE');
  });
});

describe('PR1-M9 ownership transfer functions (landregistry 1.2.0)', () => {
  it('allows the transfer functions on the right endpoint only', () => {
    assert.deepEqual(
      validateCall({ function: 'AnchorOwnershipTransfer', args: ['{}'] }, SUBMIT_FUNCTIONS),
      { fn: 'AnchorOwnershipTransfer', args: ['{}'] },
    );
    assert.equal(
      typeof validateCall({ function: 'AnchorOwnershipTransfer', args: ['{}'] }, EVALUATE_FUNCTIONS),
      'string',
    );
    for (const [fn, args] of [
      ['GetOwnershipTransfer', ['xfer:v1:x']],
      ['VerifyOwnershipTransfer', ['xfer:v1:x', 'a'.repeat(64)]],
      ['GetParcelOwnershipChain', ['p']],
    ] as const) {
      assert.deepEqual(validateCall({ function: fn, args: [...args] }, EVALUATE_FUNCTIONS), {
        fn,
        args: [...args],
      });
      assert.equal(typeof validateCall({ function: fn, args: [...args] }, SUBMIT_FUNCTIONS), 'string');
    }
    // No update/delete of a transfer is ever allowed.
    for (const fn of ['UpdateOwnershipTransfer', 'DeleteOwnershipTransfer', 'TransferOwnership']) {
      assert.equal(typeof validateCall({ function: fn, args: ['{}'] }, SUBMIT_FUNCTIONS), 'string');
    }
  });

  it('maps transfer chaincode codes to permanent, not-submitted failures', () => {
    for (const [code, expected] of [
      ['SL_TRANSFER_CONFLICT', 'ANCHOR_CONFLICT'],
      ['SL_TRANSFER_STALE', 'ANCHOR_CONFLICT'],
      ['SL_TRANSFER_CERTIFICATE_INVALID', 'CHAINCODE_VALIDATION'],
      ['SL_CERTIFICATE_STATE_NOT_CURRENT', 'CHAINCODE_VALIDATION'],
    ] as const) {
      const c = classify({
        phase: 'ENDORSE',
        grpcCode: GRPC.ABORTED,
        messages: ['failed to endorse', `NLAMSP@peer0: chaincode response 500, ${code}: detail`],
      });
      assert.equal(c.classification, expected, code);
      assert.equal(c.retryable, false, code);
      assert.equal(c.submitted, 'NO', code);
      assert.equal(c.chaincodeCode, code);
    }
  });
});
