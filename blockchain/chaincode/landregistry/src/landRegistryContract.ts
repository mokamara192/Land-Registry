import { Context, Contract, Info, Returns, Transaction } from 'fabric-contract-api';

import {
  ANCHOR_INPUT_FIELDS,
  AnchorInput,
  AnchorRecord,
  ChaincodeError,
  SUPPORTED_ANCHOR_SCHEMAS,
  SUPPORTED_EVENT_TYPES,
  isoTimestamp,
  parseAnchorInput,
  sameAnchor,
  stableStringify,
  validateAnchorId,
  validateHash,
  validateParcelId,
} from './anchor';

/** Only the Prototype National Land Authority application identity may anchor. */
export const ANCHOR_WRITER_MSPS = ['NLAMSP'] as const;
/** Both synthetic organisations may read anchors. */
export const ANCHOR_READER_MSPS = ['NLAMSP', 'DLAMSP'] as const;

export const CONTRACT_NAME = 'landregistry';
export const CONTRACT_VERSION = '1.0.0';
export const REGISTRATION_ANCHORED_EVENT = 'RegistrationAnchored';

const ANCHOR_KEY_TYPE = 'anchor';
const PARCEL_INDEX_TYPE = 'parcelAnchor';
const MAX_PAGE_SIZE = 100;

interface HistoryEntry {
  readonly txId: string;
  readonly timestamp: string;
  readonly isDelete: boolean;
}

function requireMsp(ctx: Context, allowed: readonly string[], action: string): void {
  const msp = ctx.clientIdentity.getMSPID();
  if (!allowed.includes(msp)) {
    throw new ChaincodeError('SL_ACCESS_DENIED', `${msp} may not ${action}`);
  }
}

function decode(bytes: Uint8Array): string {
  return Buffer.from(bytes).toString('utf8');
}

function timestampToIso(ts: { seconds: unknown; nanos?: unknown } | undefined): string {
  if (!ts) {
    return '';
  }
  const millis = Number(ts.seconds) * 1000 + Math.floor(Number(ts.nanos ?? 0) / 1_000_000);
  return new Date(millis).toISOString();
}

/**
 * PR1-M7 landregistry contract.
 *
 * PROTOTYPE: the ledger is an integrity and audit witness for registrations held in
 * PostgreSQL/PostGIS (ADR-0003). It is not a register of title and holds no
 * personal data. Transfers (M9) and certificates (M8) are not implemented here;
 * `eventType` and the parcel index are shaped so they can be added without
 * redesigning the state model.
 */
@Info({
  title: 'SL-DLRBVP landregistry (prototype)',
  description: 'Hash-only registration anchors. Synthetic data. No legal effect.',
})
export class LandRegistryContract extends Contract {
  constructor() {
    super(CONTRACT_NAME);
  }

  @Transaction(false)
  @Returns('string')
  public async GetContractInfo(ctx: Context): Promise<string> {
    requireMsp(ctx, ANCHOR_READER_MSPS, 'read the contract');
    return stableStringify({
      contract: CONTRACT_NAME,
      version: CONTRACT_VERSION,
      supportedSchemas: [...SUPPORTED_ANCHOR_SCHEMAS],
      supportedEventTypes: [...SUPPORTED_EVENT_TYPES],
      prototype: true,
    });
  }

  /**
   * Record one registration anchor.
   *
   * Idempotent on the business key `anchorId` (`reg:v1:<registrationRef>`):
   *  - same key, identical fields  -> returns the existing anchor, writes nothing;
   *  - same key, different fields  -> SL_ANCHOR_CONFLICT (never overwritten);
   *  - another INITIAL_REGISTRATION already anchored for the parcel ->
   *    SL_PARCEL_ALREADY_ANCHORED.
   */
  @Transaction()
  @Returns('string')
  public async AnchorRegistration(ctx: Context, anchorJson: string): Promise<string> {
    requireMsp(ctx, ANCHOR_WRITER_MSPS, 'anchor a registration');
    const input = parseAnchorInput(anchorJson);
    const anchorKey = ctx.stub.createCompositeKey(ANCHOR_KEY_TYPE, [input.anchorId]);

    const existingBytes = await ctx.stub.getState(anchorKey);
    if (existingBytes && existingBytes.length > 0) {
      const existing = JSON.parse(decode(existingBytes)) as AnchorRecord;
      if (sameAnchor(existing, input)) {
        return stableStringify({ status: 'ALREADY_ANCHORED', anchor: existing });
      }
      throw new ChaincodeError(
        'SL_ANCHOR_CONFLICT',
        `anchor ${input.anchorId} exists with different content`,
      );
    }

    for (const other of await this.parcelAnchorIds(ctx, input.parcelId)) {
      if (other === input.anchorId) {
        continue;
      }
      const otherRecord = await this.readAnchor(ctx, other);
      if (otherRecord && otherRecord.eventType === 'INITIAL_REGISTRATION') {
        throw new ChaincodeError(
          'SL_PARCEL_ALREADY_ANCHORED',
          `parcel ${input.parcelId} already has initial registration ${other}`,
        );
      }
    }

    const fields = Object.fromEntries(
      ANCHOR_INPUT_FIELDS.map((field) => [field, input[field]]),
    ) as AnchorInput;
    const record: AnchorRecord = {
      ...fields,
      docType: 'registrationAnchor',
      txId: ctx.stub.getTxID(),
      txTimestamp: isoTimestamp(ctx.stub.getDateTimestamp()),
      submitterMspId: ctx.clientIdentity.getMSPID(),
    };

    await ctx.stub.putState(anchorKey, Buffer.from(stableStringify(record), 'utf8'));
    await ctx.stub.putState(
      ctx.stub.createCompositeKey(PARCEL_INDEX_TYPE, [input.parcelId, input.anchorId]),
      Buffer.from(stableStringify({ anchorId: input.anchorId }), 'utf8'),
    );
    // Privacy-safe event: identifiers and the commitment only.
    ctx.stub.setEvent(
      REGISTRATION_ANCHORED_EVENT,
      Buffer.from(
        stableStringify({
          anchorId: input.anchorId,
          anchorSchema: input.anchorSchema,
          eventType: input.eventType,
          parcelRef: input.parcelRef,
          payloadHash: input.payloadHash,
        }),
        'utf8',
      ),
    );
    return stableStringify({ status: 'ANCHORED', anchor: record });
  }

  @Transaction(false)
  @Returns('string')
  public async GetRegistrationAnchor(ctx: Context, anchorId: string): Promise<string> {
    requireMsp(ctx, ANCHOR_READER_MSPS, 'read anchors');
    validateAnchorId(anchorId);
    const record = await this.readAnchor(ctx, anchorId);
    return stableStringify(record ? { found: true, anchor: record } : { found: false, anchorId });
  }

  /** Compare an expected commitment with the ledger. Read-only; never rewrites. */
  @Transaction(false)
  @Returns('string')
  public async VerifyRegistration(
    ctx: Context,
    anchorId: string,
    expectedPayloadHash: string,
  ): Promise<string> {
    requireMsp(ctx, ANCHOR_READER_MSPS, 'verify anchors');
    validateAnchorId(anchorId);
    validateHash(expectedPayloadHash, 'expectedPayloadHash');
    const record = await this.readAnchor(ctx, anchorId);
    if (!record) {
      return stableStringify({ anchorId, found: false, match: false });
    }
    return stableStringify({
      anchorId,
      found: true,
      match: record.payloadHash === expectedPayloadHash,
      anchoredPayloadHash: record.payloadHash,
      txId: record.txId,
      txTimestamp: record.txTimestamp,
    });
  }

  /** Every anchor for a parcel with each anchor key's ledger history. */
  @Transaction(false)
  @Returns('string')
  public async GetParcelHistory(ctx: Context, parcelId: string): Promise<string> {
    requireMsp(ctx, ANCHOR_READER_MSPS, 'read parcel history');
    validateParcelId(parcelId);
    const events: Array<AnchorRecord & { keyHistory: HistoryEntry[] }> = [];
    for (const anchorId of await this.parcelAnchorIds(ctx, parcelId)) {
      const record = await this.readAnchor(ctx, anchorId);
      if (!record) {
        continue;
      }
      const keyHistory: HistoryEntry[] = [];
      const iterator = await ctx.stub.getHistoryForKey(
        ctx.stub.createCompositeKey(ANCHOR_KEY_TYPE, [anchorId]),
      );
      try {
        let result = await iterator.next();
        while (!result.done) {
          keyHistory.push({
            txId: result.value.txId,
            timestamp: timestampToIso(result.value.timestamp),
            isDelete: Boolean(result.value.isDelete),
          });
          result = await iterator.next();
        }
      } finally {
        await iterator.close();
      }
      events.push({ ...record, keyHistory });
    }
    events.sort((a, b) => a.txTimestamp.localeCompare(b.txTimestamp));
    return stableStringify({ parcelId, events });
  }

  /** Paged listing of all anchors (read-only), for privacy audits and admin views. */
  @Transaction(false)
  @Returns('string')
  public async ListAnchors(ctx: Context, pageSize: string, bookmark: string): Promise<string> {
    requireMsp(ctx, ANCHOR_READER_MSPS, 'list anchors');
    const size = Number.parseInt(pageSize, 10);
    if (!Number.isInteger(size) || size < 1 || size > MAX_PAGE_SIZE) {
      throw new ChaincodeError('SL_VALIDATION', `pageSize must be 1..${MAX_PAGE_SIZE}`);
    }
    const { iterator, metadata } = await ctx.stub.getStateByPartialCompositeKeyWithPagination(
      ANCHOR_KEY_TYPE,
      [],
      size,
      bookmark ?? '',
    );
    const anchors: AnchorRecord[] = [];
    try {
      let result = await iterator.next();
      while (!result.done) {
        anchors.push(JSON.parse(decode(result.value.value)) as AnchorRecord);
        result = await iterator.next();
      }
    } finally {
      await iterator.close();
    }
    return stableStringify({
      anchors,
      fetched: metadata.fetchedRecordsCount,
      bookmark: metadata.bookmark,
    });
  }

  private async readAnchor(ctx: Context, anchorId: string): Promise<AnchorRecord | null> {
    const bytes = await ctx.stub.getState(
      ctx.stub.createCompositeKey(ANCHOR_KEY_TYPE, [anchorId]),
    );
    if (!bytes || bytes.length === 0) {
      return null;
    }
    return JSON.parse(decode(bytes)) as AnchorRecord;
  }

  private async parcelAnchorIds(ctx: Context, parcelId: string): Promise<string[]> {
    const ids: string[] = [];
    const iterator = await ctx.stub.getStateByPartialCompositeKey(PARCEL_INDEX_TYPE, [parcelId]);
    try {
      let result = await iterator.next();
      while (!result.done) {
        const { attributes } = ctx.stub.splitCompositeKey(result.value.key);
        ids.push(attributes[1]);
        result = await iterator.next();
      }
    } finally {
      await iterator.close();
    }
    return ids.sort();
  }
}
