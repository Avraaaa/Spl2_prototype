# Phone app — recommended tech stack

Goal: deploy the website (API on **Railway**, frontend on **Vercel**) and ship a real mobile app (Android + iOS) that
talks to the same backend, so web and phone always show the same data.

## Recommendation: Capacitor wrapping the existing React app

**Use [Capacitor](https://capacitorjs.com) (Ionic's native runtime) around the existing `apps/web` React + Vite build**, plus a
small backend change: token authentication for the mobile client.

### Why Capacitor fits this project

1. **One UI codebase, so mobile and web can never drift apart.** The portal has many screens: requests, the Kanban request board,
   internal tasks, analytics charts, reports, admin pages and the two role-based experiences (client portal and DataSoft console).
   Every new feature task (P8, P9, …) lands in web *and* phone with one build and no second implementation. For a solo owner,
   this is the main factor.
2. **The existing stack runs unchanged in the WebView.** React 19, React Router, TanStack Query, `openapi-fetch` with the
   generated OpenAPI types, and the inline-SVG charts (no chart library) all work inside a WebView. The analytics task already
   required a usable layout at 360 px width.
3. **Native features through plugins:** push notifications (`@capacitor/push-notifications`, FCM/APNs), secure token storage
   (Keychain/Keystore), biometric unlock, camera/file picker for attachments, the native share sheet, app-resume events and
   network status.
4. **It respects the repository policy.** It is TypeScript and npm only. It adds a separate `apps/mobile` npm package with its
   own `package-lock.json`, so the frozen web lockfile stays untouched. There is no new language and no rewrite of Django or FastAPI.
5. **Low cost and risk.** Capacitor is free and open source. Builds are plain Android Studio / Xcode projects with no
   lock-in. Android can be built on this Windows laptop.

### Alternatives considered

| Option | Reuse of current code | Why not (for now) |
|---|---|---|
| **Expo / React Native** | Types, API client, TanStack Query and pure helpers (`boardModel.ts`, analytics helpers, roles) are reusable, but **every screen and all CSS must be rewritten** (no DOM, no CSS files, SVG charts need `react-native-svg`). | Best native feel, but it creates a second UI that must be kept in sync with every web change. It is the best choice later if the app needs heavy native UX. It is too costly for one developer today. |
| **Flutter** | None (Dart). Loses the generated TypeScript types. | Full rewrite in a second language, and it violates the TypeScript-first policy. |
| **PWA only** | 100% | No app-store presence, and push on iOS works only after "Add to Home Screen". Still worth enabling as a cheap bonus. |
| **Capacitor with `server.url` pointing at the Vercel site** | 100% | Apple often rejects "website wrappers" (guideline 4.2), and the app is blank offline. Bundle the build instead. |

## How the phone stays "synced properly"

- **Single source of truth.** Django/PostgreSQL on Railway owns all data. Web and phone call the same `/api/...` endpoints with
  the same generated types. Nothing business-critical is stored only on the device.
- **Fresh data on resume.** Wire TanStack Query's `focusManager` to Capacitor's `App` `appStateChange` event and its
  `onlineManager` to the `Network` plugin. Queries then refetch when the app returns to the foreground or regains a connection.
- **Concurrent edits are already safe.** Workflow actions send `version`, and the API returns **409** on stale data. The phone
  shows "This request changed; reload" exactly like the web.
- **Push notifications** come from the existing Django notifications domain. Add a `DeviceToken(user, platform, token)` model and send
  through FCM (which also delivers to iOS through APNs). The payload carries only an ID and a generic text, for example "SR-1024 was updated".
  Never put request text, OTPs, account numbers or bank names in a push payload, because lock screens show it.
- **App updates and API versions.** Keep API changes backward-compatible (add fields, don't rename). Add a small
  `/api/meta/min-client-version/` check so very old app builds ask the user to update.

## Required backend changes (Django owns these)

1. **Mobile authentication.** The web uses Django session cookies plus CSRF, with `SameSite=Lax`. From the app's origin
   (`capacitor://localhost` / `https://localhost`) to the Railway domain, those are third-party cookies. iOS WKWebView blocks
   them, so cookie login is unreliable there. Add a **short-lived bearer token** issued at login. Use an expiring,
   revocable token such as `django-rest-knox`, or DRF's TokenAuthentication with an expiry wrapper. Store the token in
   Keychain/Keystore through a secure-storage plugin. Header-authenticated requests do not need CSRF. Tenant scoping, RBAC and audit
   stay server-side and unchanged. This is a security change, so it needs an ADR and an update to
   `docs/security-invariants.md`, with tests for token expiry, logout revocation, and two banks plus an unauthorized user.
2. **CORS.** Allow exactly the Capacitor origins and the Vercel domain (`django-cors-headers`), with no wildcard.
3. **Device tokens and push** as described above. Tokens are deleted on logout and on user deactivation.
4. **Attachment downloads** through the existing authenticated endpoint. Open them with the native viewer/share sheet.

## Deployment layout

```
 Phone app (Capacitor) ──HTTPS + Bearer──▶ Railway: Django API ──private network──▶ Railway: FastAPI ML (no public URL)
 Browser ──▶ Vercel (static Vite build)                 │
          └─ /api/* rewrite to Railway (same-site cookies) └──▶ Railway: PostgreSQL + pgvector
```

- **Vercel:** build `apps/web` and add a rewrite `/api/:path*` → `https://<railway-api>/api/:path*`. The browser then sees one site,
  and the existing session cookies, CSRF and `SameSite=Lax` keep working without changes.
- **Railway:** Django (gunicorn) plus PostgreSQL with pgvector. The ML service runs on Railway's private network only, keeping the
  rule that FastAPI is private and never authenticates bank users. The core app keeps working if ML is offline.
- **Phone:** calls the Railway API URL directly, set with a build-time `VITE_API_BASE_URL`. `client.ts` already accepts `baseUrl`.

## Suggested phases

1. Deploy web: Railway (API, DB, ML) and Vercel (frontend with the `/api` rewrite). Verify all roles in a browser.
2. Backend task: bearer tokens for mobile, CORS, the `DeviceToken` model, and tests (two banks, unauthorized user, expiry/revocation).
3. `apps/mobile`: Capacitor project (Android first, buildable on Windows). It loads the bundled `apps/web` build with an auth adapter
   that uses the bearer token instead of cookies on native, plus resume/online refetch.
4. Push notifications, biometric unlock, and a native file picker and viewer for attachments.
5. Store release: an internal test track on Google Play, then TestFlight. **Paid accounts need owner approval:** Google Play is a
   one-time $25 fee, and the Apple Developer Program costs $99/year. iOS builds need a Mac or a cloud build service.

## Security notes for a banking client app

- Masking still happens server-side before anything is stored. The app sends raw input exactly like the web form does.
- Do not cache request bodies on the device beyond TanStack Query's in-memory cache, with no persistent query cache. Clear
  everything on logout and when the user switches accounts.
- Android: consider `FLAG_SECURE` (no screenshots or recent-apps preview) on request screens. iOS: blur the app on background.
- Keep TLS only, with no cleartext exceptions in `AndroidManifest`/`Info.plist`.
