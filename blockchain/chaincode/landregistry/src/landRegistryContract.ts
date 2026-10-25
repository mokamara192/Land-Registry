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
import {
  TRANSFER_EVENT_TYPES,
  TRANSFER_INPUT_FIELDS,
  TRANSFER_SCHEMA,
  TransferInput,
  TransferRecord,
  parseTransferInput,
  validateTransferKey,
} from './transfer';

/** Only the Prototype National Land Authority application identity may anchor. */
export const ANCHOR_WRITER_MSPS = ['NLAMSP'] as const;
/** Both synthetic organisations may read anchors. */
export const ANCHOR_READER_MSPS = ['NLAMSP', 'DLAMSP'] as const;

export const CONTRACT_NAME = 'landregistry';
export const CONTRACT_VERSION = '1.2.0';
export const REGISTRATION_ANCHORED_EVENT = 'RegistrationAnchored';
export const CERTIFICATE_ISSUED_EVENT = 'CertificateIssued';
export const CERTIFICATE_REVOKED_EVENT = 'CertificateRevoked';
export const OWNERSHIP_TRANSFERRED_EVENT = 'OwnershipTransferred';

const ANCHOR_KEY_TYPE = 'anchor';
const PARCEL_INDEX_TYPE = 'parcelAnchor';
const CERTIFICATE_KEY_TYPE = 'certificate';
const CERTIFICATE_REVOCATION_KEY_TYPE = 'certificateRevocation';
const PARCEL_CERTIFICATE_INDEX_TYPE = 'parcelCertificate';
// PR1-M9 (1.2.0). All write-once; nothing is ever updated or deleted.
const TRANSFER_KEY_TYPE = 'transfer';
const PARCEL_TRANSFER_INDEX_TYPE = 'parcelTransfer';
const OWNERSHIP_STATE_INDEX_TYPE = 'parcelOwnershipState';
const OWNERSHIP_SUCCESSOR_TYPE = 'ownershipSuccessor';
const CERTIFICATE_SUPERSESSION_KEY_TYPE = 'certificateSupersession';
const MAX_PAGE_SIZE = 100;

interface SupersessionRecord {
  readonly docType: 'certificateSupersession';
  readonly certificateKey: string;
  readonly transferKey: string;
  readonly txId: string;
  readonly txTimestamp: string;
}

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

function certificateStatus(
  revocation: CertificateRevocationRecord | null,
  supersession: SupersessionRecord | null,
): 'REVOKED' | 'SUPERSEDED' | 'ISSUED' {
  if (revocation) {
    return 'REVOKED';
  }
  return supersession ? 'SUPERSEDED' : 'ISSUED';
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
 * 1.2.0 (PR1-M9) anchors prototype ownership transfers as hash-only evidence of
 * a transfer approved in PostgreSQL. A transfer record is not a conveyance and
 * the ledger is not the ownership authority.
 *
 * State (composite keys):
 *   anchor[anchorId]                          registration anchor (M7)
 *   parcelAnchor[parcelId, anchorId]          parcel -> anchors index (M7)
 *   certificate[certificateKey]               certificate issuance record (M8)
 *   certificateRevocation[certificateKey]     certificate revocation record (M8)
 *   parcelCertificate[parcelId, certificateKey]  parcel -> certificates index (M8)
 *   transfer[transferKey]                     ownership transfer record (M9)
 *   parcelTransfer[parcelId, transferKey]     parcel -> transfers index (M9)
 *   parcelOwnershipState[parcelId, stateRef]  state created by a transfer (M9)
 *   ownershipSuccessor[parcelId, stateRef]    the transfer that consumed a state (M9)
 *   certificateSupersession[certificateKey]   transfer that superseded a certificate (M9)
 * No record is ever updated or deleted. The current ledger ownership state of a
 * parcel is the registration anchor's state followed along the successor
 * chain; a state has at most one successor (one logical transfer).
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
      supportedSchemas: [...SUPPORTED_ANCHOR_SCHEMAS, CERTIFICATE_SCHEMA, TRANSFER_SCHEMA],
      supportedEventTypes: [
        ...SUPPORTED_EVENT_TYPES,
        ...CERTIFICATE_EVENT_TYPES,
        ...TRANSFER_EVENT_TYPES,
      ],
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

    // PR1-M9: the certificate must describe the CURRENT ledger ownership state.
    // A TRANSFER certificate names a state an anchored transfer created; an
    // INITIAL_REGISTRATION certificate may not name a state already transferred.
    if (input.issuanceContext === 'TRANSFER') {
      const source = await this.ownershipStateSource(ctx, input.parcelId, input.ownershipStateRef);
      if (!source) {
        throw new ChaincodeError(
          'SL_CERTIFICATE_STATE_NOT_CURRENT',
          `ownership state ${input.ownershipStateRef} was not created by an anchored transfer`,
        );
      }
    }
    if (await this.successorOf(ctx, input.parcelId, input.ownershipStateRef)) {
      throw new ChaincodeError(
        'SL_CERTIFICATE_STATE_NOT_CURRENT',
        `ownership state ${input.ownershipStateRef} has already been transferred`,
      );
    }

    for (const other of await this.parcelCertificateKeys(ctx, input.parcelId)) {
      if (other === input.certificateKey) {
        continue;
      }
      // Inactive: revoked (M8) or superseded by an anchored transfer (M9).
      if (
        !(await this.readRevocation(ctx, other)) &&
        !(await this.readSupersession(ctx, other))
      ) {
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
    const supersession = await this.readSupersession(ctx, certificateKey);
    return stableStringify({
      found: true,
      certificateKey,
      certificate,
      revocation,
      supersession,
      status: certificateStatus(revocation, supersession),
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
    const supersession = await this.readSupersession(ctx, certificateKey);
    return stableStringify({
      certificateKey,
      found: true,
      match: certificate.pdfSha256 === pdfSha256,
      status: certificateStatus(revocation, supersession),
      issuedTxId: certificate.txId,
      revoked: revocation !== null,
      superseded: supersession !== null,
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

  // -------------------------------------------------------------------------
  // PR1-M9 ownership transfers (1.2.0)
  // -------------------------------------------------------------------------

  /**
   * Record one prototype ownership transfer.
   *
   * Idempotent on `transferKey` (`xfer:v1:<transferId>`):
   *  - same key, identical fields -> ALREADY_ANCHORED, writes nothing;
   *  - same key, different fields -> SL_TRANSFER_CONFLICT (never overwritten).
   * Ownership guard (in addition to the PostgreSQL transaction guard):
   *  - the registration anchor must exist and agree on parcel, reference and hash;
   *  - `previousOwnershipStateRef` must be a state known for the parcel (its
   *    registration state, or a state an earlier transfer created) and must
   *    still be CURRENT, i.e. not yet consumed by another transfer; otherwise
   *    SL_TRANSFER_STALE. A state has at most one successor, so two different
   *    transfers of the same ownership state can never both be recorded.
   *  - a `previousCertificateKey` must be an issued, unrevoked, unsuperseded
   *    certificate of the parcel; it is recorded as superseded by this transfer.
   * Earlier records are never modified: the transfer appends write-once keys.
   */
  @Transaction()
  @Returns('string')
  public async AnchorOwnershipTransfer(ctx: Context, transferJson: string): Promise<string> {
    requireMsp(ctx, ANCHOR_WRITER_MSPS, 'anchor an ownership transfer');
    const input = parseTransferInput(transferJson);

    const existing = await this.readTransfer(ctx, input.transferKey);
    if (existing) {
      if (sameFields<TransferInput>(existing, input, TRANSFER_INPUT_FIELDS)) {
        return stableStringify({ status: 'ALREADY_ANCHORED', transfer: existing });
      }
      throw new ChaincodeError(
        'SL_TRANSFER_CONFLICT',
        `transfer ${input.transferKey} exists with different content`,
      );
    }

    const anchor = await this.readAnchor(ctx, input.registrationAnchorKey);
    if (!anchor || anchor.eventType !== 'INITIAL_REGISTRATION') {
      throw new ChaincodeError(
        'SL_REGISTRATION_ANCHOR_MISSING',
        `registration anchor ${input.registrationAnchorKey} is not on the ledger`,
      );
    }
    if (
      anchor.parcelId !== input.parcelId ||
      anchor.parcelRef !== input.parcelRef ||
      anchor.payloadHash !== input.registrationPayloadHash
    ) {
      throw new ChaincodeError(
        'SL_REGISTRATION_ANCHOR_MISMATCH',
        `transfer ${input.transferKey} does not match registration anchor ${input.registrationAnchorKey}`,
      );
    }

    const knownState =
      anchor.ownershipStateRef === input.previousOwnershipStateRef ||
      (await this.ownershipStateSource(ctx, input.parcelId, input.previousOwnershipStateRef)) !==
        null;
    if (!knownState) {
      throw new ChaincodeError(
        'SL_TRANSFER_STALE',
        `ownership state ${input.previousOwnershipStateRef} is not a state of parcel ${input.parcelId}`,
      );
    }
    const successor = await this.successorOf(ctx, input.parcelId, input.previousOwnershipStateRef);
    if (successor) {
      throw new ChaincodeError(
        'SL_TRANSFER_STALE',
        `ownership state ${input.previousOwnershipStateRef} was already transferred by ${successor}`,
      );
    }
    if (await this.ownershipStateSource(ctx, input.parcelId, input.newOwnershipStateRef)) {
      throw new ChaincodeError(
        'SL_TRANSFER_CONFLICT',
        `ownership state ${input.newOwnershipStateRef} already exists`,
      );
    }

    if (input.previousCertificateKey !== '') {
      const certificate = await this.readCertificate(ctx, input.previousCertificateKey);
      if (
        !certificate ||
        certificate.parcelId !== input.parcelId ||
        (await this.readRevocation(ctx, input.previousCertificateKey)) ||
        (await this.readSupersession(ctx, input.previousCertificateKey))
      ) {
        throw new ChaincodeError(
          'SL_TRANSFER_CERTIFICATE_INVALID',
          `certificate ${input.previousCertificateKey} is not an active certificate of the parcel`,
        );
      }
    }

    const txId = ctx.stub.getTxID();
    const txTimestamp = isoTimestamp(ctx.stub.getDateTimestamp());
    const record: TransferRecord = {
      ...pickFields(input, TRANSFER_INPUT_FIELDS),
      docType: 'ownershipTransfer',
      txId,
      txTimestamp,
      submitterMspId: ctx.clientIdentity.getMSPID(),
    };
    const pointer = Buffer.from(stableStringify({ transferKey: input.transferKey }), 'utf8');
    await ctx.stub.putState(
      ctx.stub.createCompositeKey(TRANSFER_KEY_TYPE, [input.transferKey]),
      Buffer.from(stableStringify(record), 'utf8'),
    );
    await ctx.stub.putState(
      ctx.stub.createCompositeKey(PARCEL_TRANSFER_INDEX_TYPE, [input.parcelId, input.transferKey]),
      pointer,
    );
    await ctx.stub.putState(
      ctx.stub.createCompositeKey(OWNERSHIP_STATE_INDEX_TYPE, [
        input.parcelId,
        input.newOwnershipStateRef,
      ]),
      pointer,
    );
    await ctx.stub.putState(
      ctx.stub.createCompositeKey(OWNERSHIP_SUCCESSOR_TYPE, [
        input.parcelId,
        input.previousOwnershipStateRef,
      ]),
      pointer,
    );
    if (input.previousCertificateKey !== '') {
      const supersession: SupersessionRecord = {
        docType: 'certificateSupersession',
        certificateKey: input.previousCertificateKey,
        transferKey: input.transferKey,
        txId,
        txTimestamp,
      };
      await ctx.stub.putState(
        ctx.stub.createCompositeKey(CERTIFICATE_SUPERSESSION_KEY_TYPE, [
          input.previousCertificateKey,
        ]),
        Buffer.from(stableStringify(supersession), 'utf8'),
      );
    }
    // Privacy-safe event: opaque references and commitments only. Correctness
    // never depends on its delivery; the backend reconciles by key.
    ctx.stub.setEvent(
      OWNERSHIP_TRANSFERRED_EVENT,
      Buffer.from(
        stableStringify({
          transferKey: input.transferKey,
          transferSchema: input.transferSchema,
          parcelRef: input.parcelRef,
          previousOwnershipStateRef: input.previousOwnershipStateRef,
          newOwnershipStateRef: input.newOwnershipStateRef,
          payloadHash: input.payloadHash,
        }),
        'utf8',
      ),
    );
    return stableStringify({ status: 'ANCHORED', transfer: record });
  }

  @Transaction(false)
  @Returns('string')
  public async GetOwnershipTransfer(ctx: Context, transferKey: string): Promise<string> {
    requireMsp(ctx, ANCHOR_READER_MSPS, 'read transfers');
    validateTransferKey(transferKey);
    const transfer = await this.readTransfer(ctx, transferKey);
    if (!transfer) {
      return stableStringify({ found: false, transferKey });
    }
    const keyHistory = await this.keyHistory(
      ctx,
      ctx.stub.createCompositeKey(TRANSFER_KEY_TYPE, [transferKey]),
    );
    return stableStringify({ found: true, transferKey, transfer, keyHistory });
  }

  /** Compare an expected transfer commitment with the ledger. Read-only; never rewrites. */
  @Transaction(false)
  @Returns('string')
  public async VerifyOwnershipTransfer(
    ctx: Context,
    transferKey: string,
    expectedPayloadHash: string,
  ): Promise<string> {
    requireMsp(ctx, ANCHOR_READER_MSPS, 'verify transfers');
    validateTransferKey(transferKey);
    validateHash(expectedPayloadHash, 'expectedPayloadHash');
    const transfer = await this.readTransfer(ctx, transferKey);
    if (!transfer) {
      return stableStringify({ transferKey, found: false, match: false });
    }
    return stableStringify({
      transferKey,
      found: true,
      match: transfer.payloadHash === expectedPayloadHash,
      anchoredPayloadHash: transfer.payloadHash,
      txId: transfer.txId,
      txTimestamp: transfer.txTimestamp,
    });
  }

  /**
   * The parcel's ledger ownership chain: the registration state, then every
   * transfer in chain order, and the current state. Read-only.
   */
  @Transaction(false)
  @Returns('string')
  public async GetParcelOwnershipChain(ctx: Context, parcelId: string): Promise<string> {
    requireMsp(ctx, ANCHOR_READER_MSPS, 'read the ownership chain');
    validateParcelId(parcelId);
    let registration: AnchorRecord | null = null;
    for (const anchorId of await this.parcelAnchorIds(ctx, parcelId)) {
      const record = await this.readAnchor(ctx, anchorId);
      if (record && record.eventType === 'INITIAL_REGISTRATION') {
        registration = record;
      }
    }
    const transfers: TransferRecord[] = [];
    let current: string | null = registration ? registration.ownershipStateRef : null;
    const seen = new Set<string>();
    while (current && !seen.has(current)) {
      seen.add(current);
      const next = await this.successorOf(ctx, parcelId, current);
      if (!next) {
        break;
      }
      const transfer = await this.readTransfer(ctx, next);
      if (!transfer) {
        break;
      }
      transfers.push(transfer);
      current = transfer.newOwnershipStateRef;
    }
    return stableStringify({
      parcelId,
      registrationAnchorId: registration ? registration.anchorId : null,
      registrationOwnershipStateRef: registration ? registration.ownershipStateRef : null,
      transfers,
      currentOwnershipStateRef: current,
    });
  }

  private async readTransfer(ctx: Context, transferKey: string): Promise<TransferRecord | null> {
    const bytes = await ctx.stub.getState(
      ctx.stub.createCompositeKey(TRANSFER_KEY_TYPE, [transferKey]),
    );
    if (!bytes || bytes.length === 0) {
      return null;
    }
    return JSON.parse(decode(bytes)) as TransferRecord;
  }

  private async readSupersession(
    ctx: Context,
    certificateKey: string,
  ): Promise<SupersessionRecord | null> {
    const bytes = await ctx.stub.getState(
      ctx.stub.createCompositeKey(CERTIFICATE_SUPERSESSION_KEY_TYPE, [certificateKey]),
    );
    if (!bytes || bytes.length === 0) {
      return null;
    }
    return JSON.parse(decode(bytes)) as SupersessionRecord;
  }

  /** The transfer key that created `stateRef` for the parcel, if a transfer did. */
  private async ownershipStateSource(
    ctx: Context,
    parcelId: string,
    stateRef: string,
  ): Promise<string | null> {
    return this.readPointer(ctx, OWNERSHIP_STATE_INDEX_TYPE, [parcelId, stateRef]);
  }

  /** The transfer key that consumed `stateRef` for the parcel, if any. */
  private async successorOf(
    ctx: Context,
    parcelId: string,
    stateRef: string,
  ): Promise<string | null> {
    return this.readPointer(ctx, OWNERSHIP_SUCCESSOR_TYPE, [parcelId, stateRef]);
  }

  private async readPointer(
    ctx: Context,
    type: string,
    attributes: string[],
  ): Promise<string | null> {
    const bytes = await ctx.stub.getState(ctx.stub.createCompositeKey(type, attributes));
    if (!bytes || bytes.length === 0) {
      return null;
    }
    const value = JSON.parse(decode(bytes)) as { transferKey?: unknown };
    return typeof value.transferKey === 'string' ? value.transferKey : null;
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
