import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import { GRPC, classify, sanitise } from '../src/classify';
import { EVALUATE_FUNCTIONS, SUBMIT_FUNCTIONS, tokenMatches, validateCall } from '../src/server';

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
});
