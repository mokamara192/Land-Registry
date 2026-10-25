/**
 * SL-DLRBVP internal Fabric Gateway adapter - HTTP surface (ADR-0015).
 *
 * INTERNAL ONLY. Reachable on the private Docker network by the API and the
 * anchor worker; no port is published to the host. Every request needs the
 * shared bearer token. Function names are an allow-list and arguments are opaque
 * strings: this process makes no business decisions.
 *
 * PROTOTYPE: development Fabric network, development identity, synthetic data.
 */
import { timingSafeEqual } from 'node:crypto';
import { IncomingMessage, ServerResponse, createServer } from 'node:http';

import { classify } from './classify';
import { ClassifiedFailure, FabricClient } from './fabric';

export const SUBMIT_FUNCTIONS = new Set([
  'AnchorRegistration',
  'IssueCertificate',
  'RevokeCertificate',
  // PR1-M9 (landregistry 1.2.0)
  'AnchorOwnershipTransfer',
]);
export const EVALUATE_FUNCTIONS = new Set([
  'GetContractInfo',
  'GetRegistrationAnchor',
  'VerifyRegistration',
  'GetParcelHistory',
  'ListAnchors',
  'GetCertificate',
  'VerifyCertificate',
  'GetCertificateHistory',
  'ListCertificates',
  // PR1-M9 (landregistry 1.2.0)
  'GetOwnershipTransfer',
  'VerifyOwnershipTransfer',
  'GetParcelOwnershipChain',
]);

/**
 * Exact argument count of every allow-listed function (landregistry 1.2.0).
 * Arguments stay opaque strings; only their number is checked here, so a
 * malformed call is refused before it costs an endorsement round trip.
 */
export const FUNCTION_ARG_COUNTS: Readonly<Record<string, number>> = {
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
};

const MAX_BODY_BYTES = 16 * 1024;
const MAX_ARGS = 8;
const MAX_ARG_LENGTH = 4096;
const TX_ID = /^[0-9a-f]{64}$/;

function env(name: string, fallback?: string): string {
  const value = process.env[name] ?? fallback;
  if (value === undefined || value === '') {
    throw new Error(`${name} is required`);
  }
  return value;
}

export function tokenMatches(expected: string, header: string | undefined): boolean {
  if (!header?.startsWith('Bearer ')) {
    return false;
  }
  const provided = Buffer.from(header.slice('Bearer '.length));
  const wanted = Buffer.from(expected);
  return provided.length === wanted.length && timingSafeEqual(provided, wanted);
}

export function validateCall(
  body: unknown,
  allowed: Set<string>,
): { fn: string; args: string[] } | string {
  if (typeof body !== 'object' || body === null || Array.isArray(body)) {
    return 'body must be a JSON object';
  }
  const { function: fn, args } = body as { function?: unknown; args?: unknown };
  if (typeof fn !== 'string' || !allowed.has(fn)) {
    return 'function is not permitted';
  }
  if (!Array.isArray(args) || args.length > MAX_ARGS) {
    return `args must be an array of at most ${MAX_ARGS} strings`;
  }
  if (!args.every((a) => typeof a === 'string' && a.length <= MAX_ARG_LENGTH)) {
    return `args must be strings of at most ${MAX_ARG_LENGTH} characters`;
  }
  const expected = FUNCTION_ARG_COUNTS[fn];
  if (expected === undefined || args.length !== expected) {
    return `${fn} takes exactly ${expected ?? 0} argument(s)`;
  }
  return { fn, args: args as string[] };
}

function send(res: ServerResponse, status: number, payload: unknown): void {
  const body = JSON.stringify(payload);
  res.writeHead(status, {
    'Content-Type': 'application/json',
    'Content-Length': Buffer.byteLength(body),
    'Cache-Control': 'no-store',
  });
  res.end(body);
}

async function readJson(req: IncomingMessage): Promise<unknown> {
  const chunks: Buffer[] = [];
  let size = 0;
  for await (const chunk of req) {
    size += (chunk as Buffer).length;
    if (size > MAX_BODY_BYTES) {
      throw new Error('body too large');
    }
    chunks.push(chunk as Buffer);
  }
  return JSON.parse(Buffer.concat(chunks).toString('utf8') || '{}');
}

function failureStatus(failure: ClassifiedFailure): number {
  const c = failure.error.classification;
  if (c === 'ANCHOR_CONFLICT') return 409;
  if (c === 'CHAINCODE_VALIDATION' || c === 'INVALID_PROPOSAL') return 422;
  if (c === 'AUTHORIZATION_FAILURE') return 403;
  return 503;
}

export function buildServer(fabric: FabricClient, token: string, info: Record<string, string>) {
  return createServer((req, res) => {
    void (async () => {
      try {
        if (!tokenMatches(token, req.headers.authorization)) {
          send(res, 401, { error: { classification: 'ADAPTER_UNAUTHORIZED', detail: 'missing or invalid token' } });
          return;
        }
        const url = new URL(req.url ?? '/', 'http://adapter');

        if (req.method === 'GET' && url.pathname === '/v1/health') {
          try {
            const contract = JSON.parse(await fabric.evaluate('GetContractInfo', []));
            send(res, 200, { ok: true, ...info, contract });
          } catch (err) {
            const error = err instanceof ClassifiedFailure ? err.error : classify({ phase: 'CONNECT', messages: [String(err)] });
            send(res, 503, { ok: false, ...info, error });
          }
          return;
        }

        const txMatch = /^\/v1\/transactions\/([^/]+)$/.exec(url.pathname);
        if (req.method === 'GET' && txMatch) {
          if (!TX_ID.test(txMatch[1])) {
            send(res, 400, { error: { classification: 'INVALID_PROPOSAL', detail: 'invalid transaction id' } });
            return;
          }
          send(res, 200, await fabric.lookupTransaction(txMatch[1]));
          return;
        }

        if (req.method === 'POST' && (url.pathname === '/v1/evaluate' || url.pathname === '/v1/submit')) {
          const submit = url.pathname === '/v1/submit';
          let body: unknown;
          try {
            body = await readJson(req);
          } catch {
            send(res, 400, { error: { classification: 'INVALID_PROPOSAL', detail: 'invalid JSON body' } });
            return;
          }
          const call = validateCall(body, submit ? SUBMIT_FUNCTIONS : EVALUATE_FUNCTIONS);
          if (typeof call === 'string') {
            send(res, 400, { error: { classification: 'INVALID_PROPOSAL', detail: call } });
            return;
          }
          if (submit) {
            send(res, 200, await fabric.submit(call.fn, call.args));
          } else {
            send(res, 200, { result: await fabric.evaluate(call.fn, call.args) });
          }
          return;
        }

        send(res, 404, { error: { classification: 'INVALID_PROPOSAL', detail: 'not found' } });
      } catch (err) {
        if (err instanceof ClassifiedFailure) {
          send(res, failureStatus(err), { error: err.error });
          return;
        }
        // Never echo an unexpected internal error verbatim.
        console.error('adapter_internal_error', err instanceof Error ? err.name : typeof err);
        send(res, 500, { error: classify({ phase: 'EVALUATE', messages: ['internal adapter error'] }) });
      }
    })();
  });
}

function main(): void {
  const token = env('FABRIC_ADAPTER_TOKEN');
  if (token.length < 24) {
    throw new Error('FABRIC_ADAPTER_TOKEN must be at least 24 characters');
  }
  const settings = {
    peerEndpoint: env('FABRIC_PEER_ENDPOINT', 'peer0.nla.sl-dlrbvp.local:7051'),
    peerHostAlias: env('FABRIC_PEER_HOST_ALIAS', 'peer0.nla.sl-dlrbvp.local'),
    tlsCaFile: env('FABRIC_TLS_CA_FILE'),
    certFile: env('FABRIC_CERT_FILE'),
    keyDir: env('FABRIC_KEY_DIR'),
    mspId: env('FABRIC_MSP_ID', 'NLAMSP'),
    channel: env('FABRIC_CHANNEL', 'landchannel'),
    chaincode: env('FABRIC_CHAINCODE', 'landregistry'),
  };
  const fabric = new FabricClient(settings);
  const port = Number.parseInt(env('PORT', '8080'), 10);
  const server = buildServer(fabric, token, {
    mspId: settings.mspId,
    channel: settings.channel,
    chaincode: settings.chaincode,
  });
  server.requestTimeout = 120_000;
  server.listen(port, '0.0.0.0', () => {
    console.log(`fabric gateway adapter listening on ${port} (${settings.channel}/${settings.chaincode})`);
  });
  const shutdown = () => {
    server.close();
    fabric.close();
  };
  process.on('SIGTERM', shutdown);
  process.on('SIGINT', shutdown);
}

if (require.main === module) {
  main();
}
