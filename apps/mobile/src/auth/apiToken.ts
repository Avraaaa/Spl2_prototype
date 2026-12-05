import { configureApiClient, type ClientOptions } from '@datasoft/shared-api';

const tokenRef: { current: string | null } = { current: null };

/**
 * Configures the shared API client to send `Authorization: Bearer <token>` instead of a
 * CSRF-protected cookie (ADR-0004). Call once before rendering AuthProvider; `overrides` lets
 * tests inject a fake `fetch` without losing the bearer-token wiring below.
 */
export function initApiClient(overrides: Partial<ClientOptions> = {}): void {
  configureApiClient({ getBearerToken: () => tokenRef.current, ...overrides });
}

export function setActiveToken(token: string | null): void {
  tokenRef.current = token;
}
