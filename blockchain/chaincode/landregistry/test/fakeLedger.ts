/**
 * In-memory stand-in for the parts of the Fabric stub the contract uses, for unit
 * tests ONLY. It models the property that matters for correctness: a transaction
 * reads committed state, and its writes commit only if the function returns
 * normally. Real-network behaviour (endorsement, ordering, MVCC) is covered by the
 * integration tests against the development network.
 */
import type { Context } from 'fabric-contract-api';

interface Kv {
  key: string;
  value: Uint8Array;
}

interface Modification {
  txId: string;
  timestamp: { seconds: number; nanos: number };
  isDelete: boolean;
  value: Uint8Array;
}

function iterator<T>(items: T[]) {
  let index = 0;
  return {
    async next(): Promise<{ value: T; done: boolean }> {
      if (index < items.length) {
        return { value: items[index++], done: false };
      }
      return { value: undefined as unknown as T, done: true };
    },
    async close(): Promise<void> {},
  };
}

export class FakeLedger {
  readonly state = new Map<string, Uint8Array>();
  readonly history = new Map<string, Modification[]>();
  readonly events: Array<{ txId: string; name: string; payload: string }> = [];
  private txCounter = 0;
  private clock = Date.parse('2026-10-24T09:00:00.000Z');

  /** Run one contract call as one transaction; commit its writes only on success. */
  async invoke<T>(msp: string, call: (ctx: Context) => Promise<T>): Promise<T> {
    this.txCounter += 1;
    this.clock += 1000;
    const txId = `tx${String(this.txCounter).padStart(4, '0')}`;
    const now = this.clock;
    const writes = new Map<string, Uint8Array>();
    let pendingEvent: { name: string; payload: string } | null = null;

    const committedKeys = () => [...this.state.keys()].sort();
    const stub = {
      getTxID: () => txId,
      getDateTimestamp: () => new Date(now),
      getState: async (key: string) => this.state.get(key) ?? new Uint8Array(),
      putState: async (key: string, value: Uint8Array) => {
        writes.set(key, value);
      },
      setEvent: (name: string, payload: Uint8Array) => {
        pendingEvent = { name, payload: Buffer.from(payload).toString('utf8') };
      },
      createCompositeKey: (type: string, attrs: string[]) =>
        `\u0000${type}\u0000${attrs.map((a) => `${a}\u0000`).join('')}`,
      splitCompositeKey: (key: string) => {
        const parts = key.split('\u0000').filter((p) => p.length > 0);
        return { objectType: parts[0], attributes: parts.slice(1) };
      },
      getStateByPartialCompositeKey: async (type: string, attrs: string[]) => {
        const prefix = `\u0000${type}\u0000${attrs.map((a) => `${a}\u0000`).join('')}`;
        const items: Kv[] = committedKeys()
          .filter((k) => k.startsWith(prefix))
          .map((k) => ({ key: k, value: this.state.get(k)! }));
        return iterator(items);
      },
      getStateByPartialCompositeKeyWithPagination: async (
        type: string,
        attrs: string[],
        pageSize: number,
        bookmark: string,
      ) => {
        const prefix = `\u0000${type}\u0000${attrs.map((a) => `${a}\u0000`).join('')}`;
        const keys = committedKeys().filter((k) => k.startsWith(prefix) && (!bookmark || k >= bookmark));
        const page = keys.slice(0, pageSize);
        const next = keys[pageSize] ?? '';
        return {
          iterator: iterator(page.map((k) => ({ key: k, value: this.state.get(k)! }))),
          metadata: { fetchedRecordsCount: page.length, bookmark: next },
        };
      },
      getHistoryForKey: async (key: string) => iterator(this.history.get(key) ?? []),
    };
    const ctx = {
      stub,
      clientIdentity: { getMSPID: () => msp },
    } as unknown as Context;

    const result = await call(ctx);
    for (const [key, value] of writes) {
      this.state.set(key, value);
      const list = this.history.get(key) ?? [];
      list.push({
        txId,
        timestamp: { seconds: Math.floor(now / 1000), nanos: (now % 1000) * 1_000_000 },
        isDelete: false,
        value,
      });
      this.history.set(key, list);
    }
    if (pendingEvent) {
      this.events.push({ txId, ...(pendingEvent as { name: string; payload: string }) });
    }
    return result;
  }

  /** Every stored value, as text, for privacy assertions. */
  dump(): string {
    return [...this.state.values()].map((v) => Buffer.from(v).toString('utf8')).join('\n');
  }
}
