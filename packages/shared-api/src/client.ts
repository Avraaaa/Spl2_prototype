import createClient, { type Middleware } from 'openapi-fetch';
import type { paths } from './generated/schema';

/** Read one cookie value by exact name (Django's CSRF cookie is `csrftoken`). Browser-only. */
export function readCookie(name: string, source: string = document.cookie): string | null {
  for (const part of source.split(';')) {
    const [key, ...rest] = part.trim().split('=');
    if (key === name) return decodeURIComponent(rest.join('='));
  }
  return null;
}

const UNSAFE = new Set(['POST', 'PUT', 'PATCH', 'DELETE']);

export interface ClientOptions {
  fetch?: (input: Request) => Promise<Response>;
  /** Web: reads the CSRF cookie. Mobile: omit — there is no CSRF-protected session to carry. */
  getCookie?: (name: string) => string | null;
  /** Mobile: adds `Authorization: Bearer <token>` instead of a CSRF header. */
  getBearerToken?: () => string | null;
  baseUrl?: string;
}

/**
 * Typed client generated from contracts/openapi.yaml. Web sends session cookies and a CSRF
 * header on unsafe methods; mobile sends a bearer token instead (see ADR-0004). Authorization
 * itself is always enforced by Django, never here.
 */
export function createApiClient(options: ClientOptions = {}) {
  const client = createClient<paths>({
    baseUrl: options.baseUrl ?? globalThis.location?.origin ?? 'http://localhost',
    credentials: 'include',
    ...(options.fetch ? { fetch: options.fetch } : {}),
  });
  const authMiddleware: Middleware = {
    onRequest({ request }) {
      if (options.getBearerToken) {
        const token = options.getBearerToken();
        if (token) request.headers.set('Authorization', `Bearer ${token}`);
        return request;
      }
      if (UNSAFE.has(request.method)) {
        const getCookie = options.getCookie ?? ((name: string) => readCookie(name));
        const token = getCookie('csrftoken');
        if (token) request.headers.set('X-CSRFToken', token);
      }
      return request;
    },
  };
  client.use(authMiddleware);
  return client;
}

export type ApiClient = ReturnType<typeof createApiClient>;

let activeClient: ApiClient = createApiClient();

/** Swap the client every app (web, mobile) uses behind the shared query hooks. */
export function configureApiClient(options?: ClientOptions): ApiClient {
  activeClient = createApiClient(options);
  return activeClient;
}

export function getApiClient(): ApiClient {
  return activeClient;
}
