import { useMe, useMobileLogin, useMobileLogout, type PortalUser } from '@datasoft/shared-api';
import { router } from 'expo-router';
import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import { setActiveToken } from './apiToken';
import { clearToken, loadToken, saveToken } from './tokenStorage';

type AuthState = {
  /** False until the persisted token (if any) has been restored into the API client. */
  isReady: boolean;
  /** undefined while /auth/me is loading, null when signed out, PortalUser when signed in. */
  user: PortalUser | null | undefined;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  loginError: string | null;
};

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [isReady, setIsReady] = useState(false);
  const [loginError, setLoginError] = useState<string | null>(null);
  const me = useMe(isReady);
  const loginMutation = useMobileLogin();
  const logoutMutation = useMobileLogout();

  useEffect(() => {
    let active = true;
    loadToken().then(token => {
      if (!active) return;
      setActiveToken(token);
      setIsReady(true);
    });
    return () => {
      active = false;
    };
  }, []);

  async function login(username: string, password: string): Promise<void> {
    setLoginError(null);
    try {
      const session = await loginMutation.mutateAsync({ username, password });
      await saveToken(session.token);
      setActiveToken(session.token);
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Login failed';
      setLoginError(message);
      throw error;
    }
  }

  async function logout(): Promise<void> {
    // Always drop the local session, even if the server call failed (e.g. offline): an
    // unreachable server must never strand the device signed in. The revoke is best-effort.
    try {
      await logoutMutation.mutateAsync();
    } catch {
      // ignored — local state is cleared below regardless
    } finally {
      await clearToken();
      setActiveToken(null);
    }
  }

  const value: AuthState = {
    isReady,
    user: isReady ? me.data : undefined,
    login,
    logout,
    loginError,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}

/** Shared guard for every screen that requires a signed-in user: redirects to /login once the
 * session is confirmed absent, and tells the caller whether it is still safe to render content. */
export function useRequireAuth(): { isReady: boolean; user: PortalUser | null | undefined } {
  const { isReady, user } = useAuth();

  useEffect(() => {
    if (isReady && user === null) router.replace('/login');
  }, [isReady, user]);

  return { isReady, user };
}
