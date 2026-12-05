import { useMutation, useQueryClient } from '@tanstack/react-query';
import { errorMessage } from './authHooks';
import { getApiClient } from './client';
import type { PortalUser } from './roles';
import { resetSession } from './session';

export type MobileSession = { user: PortalUser; token: string; expiresAt: string };

/**
 * Bearer-token login for the mobile app (ADR-0004) — issues a revocable token instead of a
 * session cookie. The caller is responsible for persisting `token` (Keystore via
 * expo-secure-store) and handing it back to `configureApiClient({ getBearerToken })`.
 */
export function useMobileLogin() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (body: { username: string; password: string }): Promise<MobileSession> => {
      const { data, error } = await getApiClient().POST('/api/auth/mobile/login/', { body });
      if (!data) throw new Error(errorMessage(error, 'Login failed'));
      return { user: data.user, token: data.token, expiresAt: data.expires_at };
    },
    onSuccess: ({ user }) => resetSession(qc, user),
  });
}

/** Idempotent: revokes only the token presented on this request. Always drops local state,
 * even if the server call fails — an unreachable server should never strand the device signed in. */
export function useMobileLogout() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      await getApiClient().POST('/api/auth/mobile/logout/');
    },
    onSettled: () => resetSession(qc, null),
  });
}
