import * as AuthSession from "expo-auth-session";
import * as WebBrowser from "expo-web-browser";
import * as SecureStore from "expo-secure-store";
import { config } from "./config.ts";
import { protectedKeyOptions } from "./vault.ts";
import { SyncFailure } from "../domain/sync.ts";

WebBrowser.maybeCompleteAuthSession();
export type Principal = { id: string; principalKind: "HUMAN" | "SERVICE"; authorizationVersion: string };
export type RememberedUser = { principalId: string; issuer: string };
const rememberKey = "field.last-user";

export async function rememberedUser(): Promise<RememberedUser | null> {
  const bytes = await SecureStore.getItemAsync(rememberKey);
  if (!bytes) return null;
  const value = JSON.parse(bytes) as RememberedUser;
  if (value.issuer !== config.issuer || !/^[a-f0-9-]{36}$/.test(value.principalId)) throw new Error("Sign in to the configured registry first.");
  return value;
}
export class Session {
  private tokens: AuthSession.TokenResponse | null = null;
  private refresh: Promise<void> | null = null;
  private closed = false;
  private constructor(readonly principal: Principal, private discovery: AuthSession.DiscoveryDocument) {}

  static async signIn(): Promise<Session> {
    const discovery = await AuthSession.fetchDiscoveryAsync(config.issuer);
    // Discovery cannot redirect credentials to an unexpected origin.
    for (const endpoint of [discovery.authorizationEndpoint, discovery.tokenEndpoint, discovery.revocationEndpoint]) {
      if (endpoint && new URL(endpoint).origin !== new URL(config.issuer).origin) throw new Error("Identity endpoint origin differs.");
    }
    const request = new AuthSession.AuthRequest({ clientId: config.clientId, redirectUri: config.redirectUri,
      responseType: AuthSession.ResponseType.Code, usePKCE: true, scopes: ["openid"], extraParams: { prompt: "login", max_age: "0" } });
    const response = await request.promptAsync(discovery);
    if (response.type !== "success" || !response.params.code || response.params.state !== request.state || !request.codeVerifier) {
      throw new Error("Sign-in was not completed. Saved work is retained.");
    }
    const tokens = await AuthSession.exchangeCodeAsync({ clientId: config.clientId, redirectUri: config.redirectUri,
      code: response.params.code, extraParams: { code_verifier: request.codeVerifier } }, discovery);
    const principal = await Session.identify(tokens.accessToken);
    if (principal.principalKind !== "HUMAN") throw new Error("A human registry account is required.");
    const session = new Session(principal, discovery); session.tokens = tokens;
    await session.persist();
    await SecureStore.setItemAsync(rememberKey, JSON.stringify({ principalId: principal.id, issuer: config.issuer }));
    return session;
  }
  private static async identify(token: string): Promise<Principal> {
    const response = await fetch(`${config.api}/auth/me`, { headers: { Authorization: `Bearer ${token}` }, signal: AbortSignal.timeout(15000) });
    if (!response.ok) throw new SyncFailure(response.status);
    const body = await response.json();
    if (body.success !== true || !body.data?.id) throw new Error("Registry identity could not be verified.");
    return body.data as Principal;
  }
  private async persist(): Promise<void> {
    if (this.tokens?.refreshToken) await SecureStore.setItemAsync(`refresh.${this.principal.id}`, this.tokens.refreshToken, protectedKeyOptions);
  }
  async token(): Promise<string> {
    if (this.closed || !this.tokens) throw new SyncFailure(401);
    if (this.tokens.issuedAt + (this.tokens.expiresIn ?? 0) < Date.now() / 1000 + 60) {
      if (!this.refresh) this.refresh = (async () => {
        const refreshToken = await SecureStore.getItemAsync(`refresh.${this.principal.id}`, protectedKeyOptions);
        if (!refreshToken) throw new SyncFailure(401);
        const next = await AuthSession.refreshAsync({ clientId: config.clientId, refreshToken }, this.discovery);
        if (this.closed || (await Session.identify(next.accessToken)).id !== this.principal.id) throw new SyncFailure(401);
        this.tokens = next; await this.persist();
      })().finally(() => { this.refresh = null; });
      await this.refresh;
    }
    if (this.closed || !this.tokens) throw new SyncFailure(401);
    return this.tokens.accessToken;
  }
  async logout(): Promise<void> {
    this.closed = true;
    const tokens = this.tokens; this.tokens = null;
    await SecureStore.deleteItemAsync(`refresh.${this.principal.id}`);
    if (tokens?.refreshToken && this.discovery.revocationEndpoint) {
      // Remote revocation is best effort; lack of network cannot delay local lock or offline unlock.
      void AuthSession.revokeAsync({ clientId: config.clientId, token: tokens.refreshToken, tokenTypeHint: AuthSession.TokenTypeHint.RefreshToken }, this.discovery).catch(() => {});
    }
  }
}
