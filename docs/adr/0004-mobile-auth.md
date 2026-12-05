# ADR-0004 — Mobile app authentication: revocable bearer tokens, not shared sessions
Status: Accepted
Date: 2026-12-05
Requirement IDs: N-01, N-07, N-11

## Context
The Expo/React Native mobile app (`phone_app.md`) talks to the same Django/DRF API as the
web portal, but cannot use the web flow as-is: it has no CSRF-protected browser context, and
the web session cookie is `SameSite=Lax`/`HttpOnly`, which React Native does not participate
in on its own. A decision is needed for how the mobile app authenticates, independent of the
existing session + CSRF flow, without weakening it or forcing the web client through a new path.

## Decision
Add a second, additive authentication mechanism scoped to mobile:

- `MobileToken(user, token_hash, expires_at, last_used_at, revoked_at)` — only the SHA-256
  digest of the token is stored (same pattern as `PasswordResetToken`); the raw value is
  returned to the client exactly once, at `POST /api/auth/mobile/login/`, and stored client-side
  in Android Keystore via `expo-secure-store`.
- `MobileTokenAuthentication` (DRF `BaseAuthentication`) reads `Authorization: Bearer <token>`,
  rejects missing/expired/revoked tokens or an inactive user, and is appended (not substituted)
  to `DEFAULT_AUTHENTICATION_CLASSES` alongside `SessionAuthentication`. Bearer requests carry
  no ambient browser credential, so they are not CSRF-protected; cookie-based requests are
  unaffected and keep the existing CSRF enforcement.
- Tokens expire after `MOBILE_TOKEN_TTL_DAYS` (default 30) and are individually revocable
  (`POST /api/auth/mobile/logout/`) or bulk-revocable (deactivation).
- `DeviceToken(user, platform, token)` stores an opaque FCM/APNs push identifier only — never
  request text, so a device can be registered/unregistered independently of the auth token's
  lifetime. Deactivating a user deletes all of that user's device tokens and revokes all of
  their mobile tokens in the same transaction as `deactivate_user`.
- `django-cors-headers` is added with an explicit `CORS_ALLOWED_ORIGINS` allow-list (default
  the Vite dev origin) — mobile builds call the API directly, not through a browser `Origin`
  header, so this setting governs browser-based tooling only, never a wildcard.
- Tenant scoping, RBAC and audit (`domains.tenants.selectors`) are unchanged: `request.user`
  resolves identically whether set by a session or a mobile token, so every existing
  organization-scoped query, permission class and audit event applies to mobile traffic for
  free. The organization is still always derived server-side from `request.user.account`.

Rejected: `django-rest-knox`. A hand-rolled model keeps the same hashing/expiry pattern already
used for `PasswordResetToken`, avoids an extra dependency with its own auto-renewal semantics
that would need auditing, and keeps revocation logic colocated with the rest of account
lifecycle management in `domains.accounts.services`.

## Consequences
- Web is unaffected: no change to `SessionAuthentication`, CSRF, or cookie settings.
- Logout on mobile is a token revoke, not a cookie clear; multiple devices can hold independent
  tokens, each individually revocable.
- Deactivation now also revokes mobile tokens and deletes device tokens — this closes a gap
  where a deactivated user's `is_active=False` was already enough to fail session auth
  (`ModelBackend`) and will now also be enough to fail `MobileTokenAuthentication`, but the
  explicit revoke/delete additionally stops queued push delivery and makes the token
  unusable even if `is_active` were ever restored without an explicit new login.
- Migration `accounts/0004_devicetoken_mobiletoken.py` adds two tables; no data migration
  needed (no prior mobile users exist).
- Rollback: drop the two mobile URLs and the `MobileTokenAuthentication` entry from
  `DEFAULT_AUTHENTICATION_CLASSES`; the migration can be reverted independently since neither
  table is referenced by other domains.
- Tests: `services/api/tests/test_mobile_auth.py` covers issue/expiry/revocation/logout,
  cross-tenant isolation (two banks), an unauthorized (no account) user, and that deactivation
  revokes tokens and deletes device tokens.

## Evidence
`services/api/config/settings.py`, `services/api/domains/accounts/{models,mobile_auth,services,api,urls}.py`,
verified 2026-12-05 against the existing `PasswordResetToken` hashing pattern and
`domains.tenants.selectors.portal_organization`.
