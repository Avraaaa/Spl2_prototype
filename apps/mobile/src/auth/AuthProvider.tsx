import { useMe, useMobileLogin, useMobileLogout, useRegisterDeviceToken, useUnregisterDeviceToken, type PortalUser } from '@datasoft/shared-api';
import { useQueryClient } from '@tanstack/react-query';
import { router } from 'expo-router';
import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import { currentDevicePlatform, getDeviceToken } from '../notifications/pushNotifications';
import { setActiveToken } from './apiToken';
import { authenticateAsync, isBiometricLockAvailable } from './biometricLock';
import { clearToken, loadToken, saveToken } from './tokenStorage';

type AuthState = {
  /** False until the persisted token (if any) has been restored into the API client. */
  isReady: boolean;
  /** undefined while /auth/me is loading, null when signed out, PortalUser when signed in. */
  user: PortalUser | null | undefined;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  loginError: string | null;
  /** False only while a returning session is waiting on a biometric prompt (see biometricLock.ts). */
  isUnlocked: boolean;
  unlock: () => Promise<boolean>;
};

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [isReady, setIsReady] = useState(false);
  const [isUnlocked, setIsUnlocked] = useState(true);
  const [loginError, setLoginError] = useState<string | null>(null);
  const me = useMe(isReady && isUnlocked);
  const loginMutation = useMobileLogin();
  const logoutMutation = useMobileLogout();
  const registerDeviceToken = useRegisterDeviceToken();
  const unregisterDeviceToken = useUnregisterDeviceToken();
  const deviceTokenRef = useRef<string | null>(null);
  const queryClient = useQueryClient();

  useEffect(() => {
    let active = true;
    loadToken().then(async token => {
      if (!active) return;
      setActiveToken(token);
      if (token && (await isBiometricLockAvailable())) setIsUnlocked(false);
      setIsReady(true);
    });
    return () => {
      active = false;
    };
  }, []);

  async function registerPush(): Promise<void> {
    try {
      const token = await getDeviceToken();
      if (!token) return;
      deviceTokenRef.current = token;
      await registerDeviceToken.mutateAsync({ platform: currentDevicePlatform(), token });
    } catch {
      // Push registration is best-effort; a failure here must never block sign-in.
    }
  }

  const signedIn = Boolean(me.data);
  useEffect(() => {
    if (isReady && isUnlocked && signedIn) void registerPush();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isReady, isUnlocked, signedIn]);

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
      if (deviceTokenRef.current) {
        try {
          await unregisterDeviceToken.mutateAsync(deviceTokenRef.current);
        } catch {
          // best-effort — the server-side token also expires with the revoked session
        }
        deviceTokenRef.current = null;
      }
      await clearToken();
      setActiveToken(null);
      setIsUnlocked(true);
      // No persistent query cache (phone_app.md): drop every cached response so the next
      // sign-in on this device never shows a prior account's data.
      queryClient.clear();
    }
  }

  async function unlock(): Promise<boolean> {
    const success = await authenticateAsync();
    if (success) setIsUnlocked(true);
    return success;
  }

  const value: AuthState = {
    isReady,
    user: isReady && isUnlocked ? me.data : undefined,
    login,
    logout,
    loginError,
    isUnlocked,
    unlock,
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
