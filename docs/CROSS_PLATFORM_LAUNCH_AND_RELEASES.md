# PrepCompass cross-platform launch and update architecture

## Product architecture

PrepCompass is one cloud-connected product with six distribution targets:

| Target | Technology / delivery | Update channel |
|---|---|---|
| Website | Existing Next.js 14 web app | Web deployment |
| Android phone/tablet | Capacitor 7 Android shell | Google Play |
| iPhone | Capacitor 7 iOS shell | App Store / TestFlight |
| iPad | Same universal iOS/iPadOS app, adaptive layouts | App Store / TestFlight |
| macOS | Tauri 2 desktop shell | Signed + notarised DMG and Tauri updater |
| Windows | Tauri 2 desktop shell | Signed MSI/EXE and Tauri updater |

All clients use the same FastAPI API, PostgreSQL database, authentication and account-scoped data. The server remains the source of truth. Native shells are not separate products or independent databases.

## Synchronisation and offline policy

- Every client reads and writes through the authenticated API.
- Keep user data and API responses out of the service-worker cache.
- Cache only static, versioned assets; do not cache session cookies, planner data, answer submissions or personal files.
- Add offline-first study sessions and queued writes only with explicit conflict resolution, idempotency keys and per-user sync cursors. This release does not claim full offline editing.
- Use responsive breakpoints for phone, tablet, laptop and desktop; support iPad split view and keyboard navigation.

## Web and PWA update mechanism

1. Merge a reviewed change to `main`.
2. CI runs backend tests, PostgreSQL integration tests and the frontend production build.
3. A tagged release builds immutable backend/frontend container images and publishes them to GHCR.
4. Deploy the web frontend and API as one compatible release; run database migrations before switching traffic.
5. The service worker checks for a new static-asset version. The client also polls `GET /api/platform/release` every ten minutes.
6. Users see a refresh prompt when a new web version is available. A minimum supported version can require a refresh for breaking/security releases.

The release endpoint is metadata only; it does not install native application binaries.

## Native app update mechanism

### Android / iOS / iPadOS
- Publish Android bundles to Google Play internal testing, then closed testing, then production.
- Publish iOS/iPadOS builds to TestFlight, then App Store review and phased release.
- Store-managed updates install the native binary and plugin/permission changes.
- Hosted web content can update independently, subject to store rules and app review policies. Do not use remote content to bypass store review or add prohibited functionality.
- Push notifications: Firebase Cloud Messaging for Android and APNs for Apple platforms, with user consent and per-device token registration.

### macOS / Windows
- Sign and notarise macOS packages; sign Windows installers.
- Publish versioned artifacts and a signed Tauri updater manifest to GitHub Releases or a stable update endpoint.
- Tauri verifies the update signature before installation. Never ship the updater private key in source control.
- Keep a stable channel initially; add beta only after production release operations are established.

## Release automation

The repository release workflow publishes backend and frontend container images to GitHub Container Registry on version tags. Deployment to a hosting provider is a separate environment-specific job and must use protected GitHub environments/secrets.

Store publishing and desktop signing require organisation-owned secrets:
- Android Play service-account JSON and upload keystore/password.
- Apple App Store Connect API key, Apple Developer signing certificate and provisioning profiles.
- macOS Developer ID certificate and notarisation credentials.
- Windows code-signing certificate/password.
- Tauri updater private key/password.

Do not create fake secrets or attempt a production store release without these credentials.

## Production hosting and operations

Before public launch choose:
- Product domain and app origin (e.g. `app.<your-domain>`) plus API origin (e.g. `api.<your-domain>`).
- Managed PostgreSQL with automated backups/PITR, or a hardened PostgreSQL deployment.
- Object storage for uploaded PDFs and generated magazines.
- TLS, secure cookies, allowed-origin list, rate limits, monitoring, error reporting and a restore drill.
- Email provider for account verification, password reset and operational notices.
- Privacy policy, terms, data retention/deletion and support contact.

Keep local Docker Compose for development. Public users must not connect to the developer's Mac or a local PostgreSQL container.

## Current implementation boundary

This change adds the PWA installability/update path, a public release metadata endpoint, Capacitor and Tauri application-shell scaffolding, and the release/operations design. It does not claim that App Store / Play Store accounts, signing identities, production hosting, push notification credentials or a public domain have been configured. Those are owner-controlled launch prerequisites.
