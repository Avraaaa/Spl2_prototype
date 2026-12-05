import { configureApiClient, type ClientOptions } from '@datasoft/shared-api';

const tokenRef: { current: string | null } = { current: null };

// The Android emulator reaches the host machine's Django dev server at 10.0.2.2, never
// localhost (see "Do I need to deploy?" in phone_app.md). A physical device or a deployed
// build must override this with its own API origin.
const DEFAULT_DEV_BASE_URL = 'http://10.0.2.2:8000';

const baseUrlRef: { current: string } = {
  current: process.env.EXPO_PUBLIC_API_BASE_URL ?? DEFAULT_DEV_BASE_URL,
};

/**
 * Configures the shared API client to send `Authorization: Bearer <token>` instead of a
 * CSRF-protected cookie (ADR-0004). Call once before rendering AuthProvider; `overrides` lets
 * tests inject a fake `fetch` without losing the bearer-token wiring below.
 */
export function initApiClient(overrides: Partial<ClientOptions> = {}): void {
  configureApiClient({ getBearerToken: () => tokenRef.current, baseUrl: baseUrlRef.current, ...overrides });
}

export function setActiveToken(token: string | null): void {
  tokenRef.current = token;
}

/** The configured API origin, for requests that must bypass the typed client (file uploads/downloads). */
export function getApiBaseUrl(): string {
  return baseUrlRef.current;
}

export function getActiveToken(): string | null {
  return tokenRef.current;
}
