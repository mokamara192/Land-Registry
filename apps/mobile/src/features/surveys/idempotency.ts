function randomHex(bytes: number): string {
  const cryptoApi = (globalThis as {
    crypto?: { getRandomValues<T extends ArrayBufferView>(values: T): T };
  }).crypto;
  if (cryptoApi === undefined || typeof cryptoApi.getRandomValues !== 'function') {
    throw new Error('Secure random values are unavailable; cannot queue a field operation safely.');
  }
  const values = new Uint8Array(bytes);
  cryptoApi.getRandomValues(values);
  return Array.from(values, (value) => value.toString(16).padStart(2, '0')).join('');
}

export function newStableOperationId(prefix: string): string {
  return `${prefix}-${randomHex(16)}`;
}

export function newIdempotencyKey(type: string): string {
  return `m5-${type}-${randomHex(24)}`;
}

export function newDatabaseKey(): string {
  return randomHex(32);
}
