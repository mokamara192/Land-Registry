import * as Crypto from "expo-crypto";
import * as SecureStore from "expo-secure-store";
import * as SQLite from "expo-sqlite";
import { Directory, File, Paths } from "expo-file-system";
import { ed25519 } from "@noble/curves/ed25519.js";
import { bytesToHex, hexToBytes } from "@noble/curves/utils.js";
import type { Store, Transaction } from "../domain/store.ts";
import type { Attachment, LocalAttachment } from "../domain/types.ts";
import { protectStorage } from "./clock.ts";

export const protectedKeyOptions: SecureStore.SecureStoreOptions = {
  requireAuthentication: true, authenticationPrompt: "Unlock your saved survey work",
  keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY,
};
const encoder = new TextEncoder();
export const toBase64 = (value: Uint8Array): string => btoa(Array.from(value, byte => String.fromCharCode(byte)).join(""));
export const fromBase64 = (value: string): Uint8Array => Uint8Array.from(atob(value), char => char.charCodeAt(0));
export const sha256 = async (bytes: Uint8Array): Promise<string> => bytesToHex(new Uint8Array(await Crypto.digest(Crypto.CryptoDigestAlgorithm.SHA256, Uint8Array.from(bytes))));

type Secrets = { database: string; attachments: string; signing: string };
export class Vault implements Store {
  private tail: Promise<unknown> = Promise.resolve();
  private locked = false;
  private constructor(readonly namespace: string, private db: SQLite.SQLiteDatabase,
    private attachmentKey: Crypto.AESEncryptionKey | null, private signingSeed: Uint8Array) {}

  static async open(issuer: string, principalId: string): Promise<Vault> {
    const namespace = await sha256(encoder.encode(`${issuer}|${principalId}`));
    const keyName = `vault.${namespace}`;
    const directory = new Directory(Paths.document, "field", namespace);
    // A missing/invalidated OS key must never cause a replacement over existing work.
    let encoded = await SecureStore.getItemAsync(keyName, protectedKeyOptions);
    if (!encoded) {
      if (directory.exists) throw new Error("The device key is unavailable. Saved work is retained; recovery is required.");
      const secret: Secrets = { database: bytesToHex(Crypto.getRandomBytes(32)), attachments: bytesToHex(Crypto.getRandomBytes(32)), signing: bytesToHex(Crypto.getRandomBytes(32)) };
      encoded = JSON.stringify(secret);
      await SecureStore.setItemAsync(keyName, encoded, protectedKeyOptions);
    }
    const secret = JSON.parse(encoded) as Secrets;
    if (![secret.database, secret.attachments, secret.signing].every(value => /^[a-f0-9]{64}$/.test(value))) throw new Error("Device key recovery is required.");
    directory.create({ intermediates: true, idempotent: true });
    await protectStorage(directory.uri);
    const db = await SQLite.openDatabaseAsync("work.db", { useNewConnection: true }, directory.uri);
    try {
      // Validated random hex only: SQLite PRAGMA key cannot use bind parameters.
      await db.execAsync(`PRAGMA key = "x'${secret.database}'";`);
      const cipher = await db.getFirstAsync<{ cipher_version: string }>("PRAGMA cipher_version");
      if (!cipher?.cipher_version) throw new Error("This build does not include SQLCipher. Use the native development build.");
      await db.execAsync("PRAGMA cipher_memory_security=ON; PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL; PRAGMA foreign_keys=ON;");
      const version = await db.getFirstAsync<{ user_version: number }>("PRAGMA user_version");
      if ((version?.user_version ?? 0) > 1) throw new Error("A newer app is required to open this saved work.");
      await db.execAsync("BEGIN IMMEDIATE; CREATE TABLE IF NOT EXISTS records(key TEXT PRIMARY KEY NOT NULL, value TEXT NOT NULL); PRAGMA user_version=1; COMMIT;");
      const integrity = await db.getFirstAsync<{ integrity_check: string }>("PRAGMA integrity_check");
      if (integrity?.integrity_check !== "ok") throw new Error("Saved work needs recovery. The original files have been retained.");
      return new Vault(namespace, db, await Crypto.AESEncryptionKey.import(secret.attachments, "hex"), hexToBytes(secret.signing));
    } catch (error) { await db.closeAsync(); throw error; }
  }

  assertUnlocked(): void { if (this.locked) throw new Error("Unlock to continue. Saved work is retained."); }
  transaction<T>(work: (tx: Transaction) => Promise<T>): Promise<T> {
    this.assertUnlocked();
    const result = this.tail.then(async () => {
      await this.db.execAsync("BEGIN IMMEDIATE");
      try {
        const value = await work({
          get: async <V>(key: string) => {
            const row = await this.db.getFirstAsync<{ value: string }>("SELECT value FROM records WHERE key=?", key);
            return row ? JSON.parse(row.value) as V : null;
          },
          put: async <V>(key: string, value: V) => { await this.db.runAsync("INSERT INTO records(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", key, JSON.stringify(value)); },
          list: async <V>(prefix: string) => (await this.db.getAllAsync<{ value: string }>("SELECT value FROM records WHERE substr(key,1,length(?))=? ORDER BY key", prefix, prefix)).map(row => JSON.parse(row.value) as V),
        });
        await this.db.execAsync("COMMIT");
        return value;
      } catch (error) { await this.db.execAsync("ROLLBACK"); throw error; }
    });
    this.tail = result.catch(() => {});
    return result;
  }
  publicKey(): string { this.assertUnlocked(); return toBase64(ed25519.getPublicKey(this.signingSeed)); }
  async sign(bytes: string): Promise<string> {
    this.assertUnlocked(); return toBase64(ed25519.sign(encoder.encode(bytes), this.signingSeed));
  }
  async importAttachment(uri: string, mediaType: Attachment["mediaType"], purpose: Attachment["purpose"]): Promise<LocalAttachment> {
    this.assertUnlocked();
    const source = new File(uri);
    if (source.size < 1 || source.size > 10 * 1024 * 1024) throw new Error("Choose a file between 1 byte and 10 MiB.");
    const bytes = await source.bytes();
    const fileId = Crypto.randomUUID();
    const directory = new Directory(Paths.document, "field", this.namespace, "attachments");
    directory.create({ intermediates: true, idempotent: true });
    const target = new File(directory, `${fileId}.gcm`);
    const aad = encoder.encode(`${this.namespace}:${fileId}`);
    try {
      const digest = await sha256(bytes);
      this.assertUnlocked();
      const sealed = await Crypto.aesEncryptAsync(bytes, this.attachmentKey!, { additionalData: aad, tagLength: 16 });
      const partial = new File(directory, `${fileId}.partial`);
      partial.create(); partial.write(await sealed.combined()); partial.move(target);
      // Verify the persisted encrypted copy before allowing the draft to reference it.
      const check = await Crypto.aesDecryptAsync(Crypto.AESSealedData.fromCombined(await target.bytes()), this.attachmentKey!, { additionalData: aad });
      try { if (await sha256(check) !== digest) throw new Error("Attachment storage verification failed."); } finally { check.fill(0); }
      return { fileId, sha256: digest, byteLength: String(bytes.length), mediaType, purpose, encryptedPath: target.uri };
    } finally { bytes.fill(0); }
  }
  async readAttachment(file: LocalAttachment): Promise<Uint8Array> {
    this.assertUnlocked();
    const expected = new File(Paths.document, "field", this.namespace, "attachments", `${file.fileId}.gcm`);
    if (file.encryptedPath !== expected.uri) throw new Error("Attachment namespace differs.");
    const plain = await Crypto.aesDecryptAsync(Crypto.AESSealedData.fromCombined(await expected.bytes()), this.attachmentKey!, {
      additionalData: encoder.encode(`${this.namespace}:${file.fileId}`),
    });
    try {
      if (String(plain.length) !== file.byteLength || await sha256(plain) !== file.sha256) throw new Error("Saved attachment integrity check failed.");
      this.assertUnlocked(); return plain;
    } catch (error) { plain.fill(0); throw error; }
  }
  async lock(): Promise<void> {
    if (this.locked) return;
    this.locked = true; this.signingSeed.fill(0); this.attachmentKey = null;
    await this.tail;
    await this.db.execAsync("PRAGMA wal_checkpoint(FULL)");
    await this.db.closeAsync();
  }
}
