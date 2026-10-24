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
import {
  CERTIFICATE_EVENT_TYPES,
  CERTIFICATE_SCHEMA,
  CertificateIssuanceRecord,
  CertificateIssueInput,
  CertificateRevocationRecord,
  CertificateRevokeInput,
  ISSUE_INPUT_FIELDS,
  REVOKE_INPUT_FIELDS,
  parseIssueInput,
  parseRevokeInput,
  pickFields,
  sameFields,
  validateCertificateKey,
} from './certificate';

/** Only the Prototype National Land Authority application identity may anchor. */
export const ANCHOR_WRITER_MSPS = ['NLAMSP'] as const;
/** Both synthetic organisations may read anchors. */
export const ANCHOR_READER_MSPS = ['NLAMSP', 'DLAMSP'] as const;

export const CONTRACT_NAME = 'landregistry';
export const CONTRACT_VERSION = '1.1.0';
export const REGISTRATION_ANCHORED_EVENT = 'RegistrationAnchored';
export const CERTIFICATE_ISSUED_EVENT = 'CertificateIssued';
export const CERTIFICATE_REVOKED_EVENT = 'CertificateRevoked';

const ANCHOR_KEY_TYPE = 'anchor';
const PARCEL_INDEX_TYPE = 'parcelAnchor';
const CERTIFICATE_KEY_TYPE = 'certificate';
const CERTIFICATE_REVOCATION_KEY_TYPE = 'certificateRevocation';
const PARCEL_CERTIFICATE_INDEX_TYPE = 'parcelCertificate';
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
 * PR1-M7/M8 landregistry contract.
 *
 * PROTOTYPE: the ledger is an integrity and audit witness for registrations held in
 * PostgreSQL/PostGIS (ADR-0003). It is not a register of title and holds no
 * personal data. M7 anchors registrations; M8 (1.1.0) anchors prototype
 * certificates against those registration anchors and records revocations.
 * Certificates are "PROTOTYPE - NOT A LEGALLY BINDING LAND TITLE"; an issuance
 * record proves only that the NLA application identity committed these hashes.
 * Transfers (M9) are not implemented; `eventType`, `issuanceContext` and the
 * parcel indexes are shaped so they can be added without redesigning the state.
 *
 * State (composite keys):
 *   anchor[anchorId]                          registration anchor (M7)
 *   parcelAnchor[parcelId, anchorId]          parcel -> anchors index (M7)
 *   certificate[certificateKey]               certificate issuance record (M8)
 *   certificateRevocation[certificateKey]     certificate revocation record (M8)
 *   parcelCertificate[parcelId, certificateKey]  parcel -> certificates index (M8)
 * No record is ever updated or deleted.
 */
@Info({
  title: 'SL-DLRBVP landregistry (prototype)',
  description:
    'Hash-only registration and prototype certificate anchors. Synthetic data. No legal effect.',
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
      supportedSchemas: [...SUPPORTED_ANCHOR_SCHEMAS, CERTIFICATE_SCHEMA],
      supportedEventTypes: [...SUPPORTED_EVENT_TYPES, ...CERTIFICATE_EVENT_TYPES],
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
      const keyHistory = await this.keyHistory(
        ctx,
        ctx.stub.createCompositeKey(ANCHOR_KEY_TYPE, [anchorId]),
      );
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

  // -------------------------------------------------------------------------
  // PR1-M8 prototype certificates
  // -------------------------------------------------------------------------

  /**
   * Record the issuance of one prototype certificate.
   *
   * Idempotent on `certificateKey` (`cert:v1:<certificateId>`):
   *  - same key, identical fields -> ALREADY_ISSUED, writes nothing;
   *  - same key, different fields -> SL_CERTIFICATE_CONFLICT (never overwritten).
   * The referenced registration anchor must exist and agree on parcel, parcel
   * reference, registration and payload hash. A parcel may hold at most one
   * unrevoked certificate.
   */
  @Transaction()
  @Returns('string')
  public async IssueCertificate(ctx: Context, certificateJson: string): Promise<string> {
    requireMsp(ctx, ANCHOR_WRITER_MSPS, 'issue a certificate');
    const input = parseIssueInput(certificateJson);
    const certificateStateKey = ctx.stub.createCompositeKey(CERTIFICATE_KEY_TYPE, [
      input.certificateKey,
    ]);

    const existing = await this.readCertificate(ctx, input.certificateKey);
    if (existing) {
      if (sameFields<CertificateIssueInput>(existing, input, ISSUE_INPUT_FIELDS)) {
        return stableStringify({ status: 'ALREADY_ISSUED', certificate: existing });
      }
      throw new ChaincodeError(
        'SL_CERTIFICATE_CONFLICT',
        `certificate ${input.certificateKey} exists with different content`,
      );
    }

    const anchor = await this.readAnchor(ctx, input.registrationAnchorKey);
    if (!anchor) {
      throw new ChaincodeError(
        'SL_REGISTRATION_ANCHOR_MISSING',
        `registration anchor ${input.registrationAnchorKey} is not on the ledger`,
      );
    }
    if (
      anchor.parcelId !== input.parcelId ||
      anchor.registrationRef !== input.registrationRef ||
      anchor.payloadHash !== input.registrationPayloadHash ||
      anchor.parcelRef !== input.parcelRef
    ) {
      throw new ChaincodeError(
        'SL_REGISTRATION_ANCHOR_MISMATCH',
        `certificate ${input.certificateKey} does not match registration anchor ${input.registrationAnchorKey}`,
      );
    }

    for (const other of await this.parcelCertificateKeys(ctx, input.parcelId)) {
      if (other === input.certificateKey) {
        continue;
      }
      if (!(await this.readRevocation(ctx, other))) {
        throw new ChaincodeError(
          'SL_PARCEL_CERTIFICATE_ACTIVE',
          `parcel ${input.parcelId} already has active certificate ${other}`,
        );
      }
    }

    const record: CertificateIssuanceRecord = {
      ...pickFields(input, ISSUE_INPUT_FIELDS),
      docType: 'certificateIssuance',
      txId: ctx.stub.getTxID(),
      txTimestamp: isoTimestamp(ctx.stub.getDateTimestamp()),
      submitterMspId: ctx.clientIdentity.getMSPID(),
    };
    await ctx.stub.putState(certificateStateKey, Buffer.from(stableStringify(record), 'utf8'));
    await ctx.stub.putState(
      ctx.stub.createCompositeKey(PARCEL_CERTIFICATE_INDEX_TYPE, [
        input.parcelId,
        input.certificateKey,
      ]),
      Buffer.from(stableStringify({ certificateKey: input.certificateKey }), 'utf8'),
    );
    // Privacy-safe event: identifiers and the PDF commitment only.
    ctx.stub.setEvent(
      CERTIFICATE_ISSUED_EVENT,
      Buffer.from(
        stableStringify({
          certificateKey: input.certificateKey,
          certificateSchema: input.certificateSchema,
          parcelRef: input.parcelRef,
          pdfSha256: input.pdfSha256,
        }),
        'utf8',
      ),
    );
    return stableStringify({ status: 'ISSUED', certificate: record });
  }

  /**
   * Record the revocation of an issued certificate. The issuance record is never
   * modified; revocation is a separate, write-once record.
   *  - identical replay        -> ALREADY_REVOKED, writes nothing;
   *  - different revocation    -> SL_CERTIFICATE_CONFLICT.
   */
  @Transaction()
  @Returns('string')
  public async RevokeCertificate(ctx: Context, revocationJson: string): Promise<string> {
    requireMsp(ctx, ANCHOR_WRITER_MSPS, 'revoke a certificate');
    const input = parseRevokeInput(revocationJson);

    const certificate = await this.readCertificate(ctx, input.certificateKey);
    if (!certificate) {
      throw new ChaincodeError(
        'SL_CERTIFICATE_NOT_FOUND',
        `certificate ${input.certificateKey} is not on the ledger`,
      );
    }
    if (certificate.certificateId !== input.certificateId) {
      throw new ChaincodeError('SL_VALIDATION', 'certificateId does not match the issued certificate');
    }

    const existing = await this.readRevocation(ctx, input.certificateKey);
    if (existing) {
      if (sameFields<CertificateRevokeInput>(existing, input, REVOKE_INPUT_FIELDS)) {
        return stableStringify({ status: 'ALREADY_REVOKED', revocation: existing, certificate });
      }
      throw new ChaincodeError(
        'SL_CERTIFICATE_CONFLICT',
        `certificate ${input.certificateKey} already revoked with different content`,
      );
    }

    const record: CertificateRevocationRecord = {
      ...pickFields(input, REVOKE_INPUT_FIELDS),
      docType: 'certificateRevocation',
      txId: ctx.stub.getTxID(),
      txTimestamp: isoTimestamp(ctx.stub.getDateTimestamp()),
      submitterMspId: ctx.clientIdentity.getMSPID(),
    };
    await ctx.stub.putState(
      ctx.stub.createCompositeKey(CERTIFICATE_REVOCATION_KEY_TYPE, [input.certificateKey]),
      Buffer.from(stableStringify(record), 'utf8'),
    );
    ctx.stub.setEvent(
      CERTIFICATE_REVOKED_EVENT,
      Buffer.from(
        stableStringify({ certificateKey: input.certificateKey, reasonCode: input.reasonCode }),
        'utf8',
      ),
    );
    return stableStringify({ status: 'REVOKED', revocation: record, certificate });
  }

  @Transaction(false)
  @Returns('string')
  public async GetCertificate(ctx: Context, certificateKey: string): Promise<string> {
    requireMsp(ctx, ANCHOR_READER_MSPS, 'read certificates');
    validateCertificateKey(certificateKey);
    const certificate = await this.readCertificate(ctx, certificateKey);
    if (!certificate) {
      return stableStringify({ found: false, certificateKey });
    }
    const revocation = await this.readRevocation(ctx, certificateKey);
    return stableStringify({
      found: true,
      certificateKey,
      certificate,
      revocation,
      status: revocation ? 'REVOKED' : 'ISSUED',
    });
  }

  /** Compare a PDF hash with the issued certificate. Read-only; never rewrites. */
  @Transaction(false)
  @Returns('string')
  public async VerifyCertificate(
    ctx: Context,
    certificateKey: string,
    pdfSha256: string,
  ): Promise<string> {
    requireMsp(ctx, ANCHOR_READER_MSPS, 'verify certificates');
    validateCertificateKey(certificateKey);
    validateHash(pdfSha256, 'pdfSha256');
    const certificate = await this.readCertificate(ctx, certificateKey);
    if (!certificate) {
      return stableStringify({
        certificateKey,
        found: false,
        match: false,
        status: null,
        issuedTxId: null,
        revoked: false,
      });
    }
    const revocation = await this.readRevocation(ctx, certificateKey);
    return stableStringify({
      certificateKey,
      found: true,
      match: certificate.pdfSha256 === pdfSha256,
      status: revocation ? 'REVOKED' : 'ISSUED',
      issuedTxId: certificate.txId,
      revoked: revocation !== null,
    });
  }

  /** Issuance and revocation records for one certificate, with key history. */
  @Transaction(false)
  @Returns('string')
  public async GetCertificateHistory(ctx: Context, certificateKey: string): Promise<string> {
    requireMsp(ctx, ANCHOR_READER_MSPS, 'read certificate history');
    validateCertificateKey(certificateKey);
    type CertificateEvent =
      | { type: 'ISSUANCE'; record: CertificateIssuanceRecord; keyHistory: HistoryEntry[] }
      | { type: 'REVOCATION'; record: CertificateRevocationRecord; keyHistory: HistoryEntry[] };
    const events: CertificateEvent[] = [];
    const certificate = await this.readCertificate(ctx, certificateKey);
    if (certificate) {
      events.push({
        type: 'ISSUANCE',
        record: certificate,
        keyHistory: await this.keyHistory(
          ctx,
          ctx.stub.createCompositeKey(CERTIFICATE_KEY_TYPE, [certificateKey]),
        ),
      });
    }
    const revocation = await this.readRevocation(ctx, certificateKey);
    if (revocation) {
      events.push({
        type: 'REVOCATION',
        record: revocation,
        keyHistory: await this.keyHistory(
          ctx,
          ctx.stub.createCompositeKey(CERTIFICATE_REVOCATION_KEY_TYPE, [certificateKey]),
        ),
      });
    }
    // Stable sort: issuance is pushed first, so equal timestamps keep that order.
    events.sort((a, b) => a.record.txTimestamp.localeCompare(b.record.txTimestamp));
    return stableStringify({ certificateKey, events });
  }

  /** Paged listing of certificate issuance records (read-only). */
  @Transaction(false)
  @Returns('string')
  public async ListCertificates(ctx: Context, pageSize: string, bookmark: string): Promise<string> {
    requireMsp(ctx, ANCHOR_READER_MSPS, 'list certificates');
    const size = Number.parseInt(pageSize, 10);
    if (!Number.isInteger(size) || size < 1 || size > MAX_PAGE_SIZE) {
      throw new ChaincodeError('SL_VALIDATION', `pageSize must be 1..${MAX_PAGE_SIZE}`);
    }
    const { iterator, metadata } = await ctx.stub.getStateByPartialCompositeKeyWithPagination(
      CERTIFICATE_KEY_TYPE,
      [],
      size,
      bookmark ?? '',
    );
    const certificates: CertificateIssuanceRecord[] = [];
    try {
      let result = await iterator.next();
      while (!result.done) {
        certificates.push(JSON.parse(decode(result.value.value)) as CertificateIssuanceRecord);
        result = await iterator.next();
      }
    } finally {
      await iterator.close();
    }
    return stableStringify({
      certificates,
      fetched: metadata.fetchedRecordsCount,
      bookmark: metadata.bookmark,
    });
  }

  private async keyHistory(ctx: Context, key: string): Promise<HistoryEntry[]> {
    const entries: HistoryEntry[] = [];
    const iterator = await ctx.stub.getHistoryForKey(key);
    try {
      let result = await iterator.next();
      while (!result.done) {
        entries.push({
          txId: result.value.txId,
          timestamp: timestampToIso(result.value.timestamp),
          isDelete: Boolean(result.value.isDelete),
        });
        result = await iterator.next();
      }
    } finally {
      await iterator.close();
    }
    return entries;
  }

  private async readCertificate(
    ctx: Context,
    certificateKey: string,
  ): Promise<CertificateIssuanceRecord | null> {
    const bytes = await ctx.stub.getState(
      ctx.stub.createCompositeKey(CERTIFICATE_KEY_TYPE, [certificateKey]),
    );
    if (!bytes || bytes.length === 0) {
      return null;
    }
    return JSON.parse(decode(bytes)) as CertificateIssuanceRecord;
  }

  private async readRevocation(
    ctx: Context,
    certificateKey: string,
  ): Promise<CertificateRevocationRecord | null> {
    const bytes = await ctx.stub.getState(
      ctx.stub.createCompositeKey(CERTIFICATE_REVOCATION_KEY_TYPE, [certificateKey]),
    );
    if (!bytes || bytes.length === 0) {
      return null;
    }
    return JSON.parse(decode(bytes)) as CertificateRevocationRecord;
  }

  private async parcelCertificateKeys(ctx: Context, parcelId: string): Promise<string[]> {
    const keys: string[] = [];
    const iterator = await ctx.stub.getStateByPartialCompositeKey(PARCEL_CERTIFICATE_INDEX_TYPE, [
      parcelId,
    ]);
    try {
      let result = await iterator.next();
      while (!result.done) {
        const { attributes } = ctx.stub.splitCompositeKey(result.value.key);
        keys.push(attributes[1]);
        result = await iterator.next();
      }
    } finally {
      await iterator.close();
    }
    return keys.sort();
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
