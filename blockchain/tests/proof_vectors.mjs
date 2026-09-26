// Independently reproduce the frozen Python fixtures with Node's byte/crypto APIs.
// This tests byte encoding and hashing, not a general-purpose RFC 8785 canonicalizer.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';

const fixture = JSON.parse(readFileSync(new URL('../fixtures/proof-commitments.json', import.meta.url), 'utf8'));
const hash = (...parts) => createHash('sha256').update(Buffer.concat(parts)).digest('hex');
for (const vector of fixture.vectors) {
  const nonce = Buffer.from(vector.nonceHex, 'hex');
  const envelope = Buffer.from(vector.canonicalEnvelope, 'utf8');
  const prefix = Buffer.concat([Buffer.from(fixture.domain, 'utf8'), Buffer.from([0])]);
  assert.equal(nonce.length, 32);
  assert.equal(hash(prefix, nonce, envelope), vector.expectedCommitment, vector.id);
  const changedNonce = Buffer.from(nonce);
  changedNonce[0] ^= 1;
  assert.notEqual(hash(prefix, changedNonce, envelope), vector.expectedCommitment);
  assert.notEqual(hash(Buffer.from('wrong-domain\0'), nonce, envelope), vector.expectedCommitment);
  assert.notEqual(hash(prefix, nonce, envelope, Buffer.from(' ')), vector.expectedCommitment);
}
assert.notEqual(fixture.vectors[0].expectedCommitment, fixture.vectors[2].expectedCommitment);
console.log(`${fixture.vectors.length} frozen proof vectors and nonce/domain/byte/version mutations passed in Node.`);
