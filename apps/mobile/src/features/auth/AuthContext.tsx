import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';

import { fetchPrincipal, type Principal } from '../../services/apiClient';
import { clearTokens, getValidAccessToken, signIn, signOut } from './authService';

/**
 * Authentication state for the app.
 *
 * The role used for navigation comes from the **API**, not from decoding the
 * token on the device. One authority decides roles and capabilities, and the
 * API re-checks them on every request, so a tampered client gains nothing.
 */

export type AuthStatus = 'checking' | 'signed_out' | 'signed_in' | 'error';

interface AuthContextValue {
  readonly status: AuthStatus;
  readonly principal: Principal | null;
  readonly error: string | null;
  readonly signIn: () => Promise<void>;
  readonly signOut: () => Promise<void>;
  readonly refreshPrincipal: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { readonly children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>('checking');
  const [principal, setPrincipal] = useState<Principal | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadPrincipal = useCallback(async (): Promise<void> => {
    const token = await getValidAccessToken();
    if (token === null) {
      setPrincipal(null);
      setStatus('signed_out');
      return;
    }

    const result = await fetchPrincipal(token);
    if (result.ok) {
      setPrincipal(result.data);
      setStatus('signed_in');
      setError(null);
      return;
    }

    if (result.status === 401) {
      // The token was rejected; treat it as signed out rather than as an error.
      await clearTokens();
      setPrincipal(null);
      setStatus('signed_out');
      return;
    }

    setError(result.error);
    setStatus('error');
  }, []);

  useEffect(() => {
    void loadPrincipal();
  }, [loadPrincipal]);

  const handleSignIn = useCallback(async (): Promise<void> => {
    setStatus('checking');
    setError(null);
    try {
      await signIn();
      await loadPrincipal();
    } catch (caught) {
      // A cancelled browser prompt is a normal outcome, not a failure.
      const message = caught instanceof Error ? caught.message : 'Sign-in failed.';
      if (/cancel/i.test(message)) {
        setStatus('signed_out');
        return;
      }
      setError('Sign-in failed. Check your connection and try again.');
      setStatus('error');
    }
  }, [loadPrincipal]);

  const handleSignOut = useCallback(async (): Promise<void> => {
    await signOut();
    setPrincipal(null);
    setError(null);
    setStatus('signed_out');
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      principal,
      error,
      signIn: handleSignIn,
      signOut: handleSignOut,
      refreshPrincipal: loadPrincipal,
    }),
    [status, principal, error, handleSignIn, handleSignOut, loadPrincipal],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (context === null) {
    throw new Error('useAuth must be used inside an AuthProvider.');
  }
  return context;
}
