# PrepCompass release operations runbook

## Versioning

Use one semantic version across the web release and native shells: `MAJOR.MINOR.PATCH`.
Create an annotated Git tag such as `v1.0.0` only after CI passes and the release notes are ready.

- PATCH: compatible fixes/content presentation.
- MINOR: backward-compatible features.
- MAJOR: incompatible API or data changes requiring a coordinated rollout.

Set deployment environment values:
- `APP_VERSION`: version served by the API.
- `MINIMUM_SUPPORTED_APP_VERSION`: oldest supported client version (normally leave unchanged).
- `RELEASE_CHANNEL`: `stable` initially.
- `RELEASE_NOTES_URL`: public release notes page.
- `ALLOWED_ORIGINS`: comma-separated production web origins.
- `PREPCOMPASS_API_URL`: GitHub Actions repository variable for the public HTTPS API URL used in the web build.

## Web release

1. Merge to `main`; required backend, PostgreSQL and frontend checks must pass.
2. Update release notes and version metadata.
3. Create and push the version tag: `git tag -a v1.0.0 -m "PrepCompass 1.0.0" && git push origin v1.0.0`.
4. GitHub Actions builds immutable API and web images and publishes them to GHCR.
5. Deploy those images to the production environment, applying database migrations as a controlled pre-deploy step.
6. Verify `/api/health`, `/api/platform/release`, login, planner, study logging, PYQ assessment and current-affairs pages.
7. The PWA checks for new service-worker assets and polls release metadata. Users receive a refresh prompt; no personal API response is cached.

The container workflow publishes images; it does not deploy to a cloud host. Configure a protected deployment environment and host-specific deployment job after selecting the hosting provider.

## Mobile release

1. Bump `apps/mobile/package.json` and native platform build numbers.
2. Build Android AAB and iOS archive using the production HTTPS app origin.
3. Sign with the protected Android upload key and Apple signing identities.
4. Upload to Play internal testing and TestFlight.
5. Test login, OAuth callback, keyboard/safe areas, deep links, file upload, session persistence, offline/error states and app resume.
6. Promote to closed/beta testing, then production/phased rollout after approval.

Web/API compatible changes can ship centrally. Changes to native plugins, permissions, SDKs or shell code require a new store submission and review.

## Desktop release

1. Bump desktop package and Tauri versions.
2. Build macOS and Windows artifacts on native runners.
3. Sign/notarise macOS packages and sign Windows MSI/NSIS installers.
4. Generate signed Tauri updater artifacts and `latest.json`.
5. Attach all artifacts and manifest to a GitHub Release.
6. Test update detection, signature rejection, interrupted download, rollback/recovery and user consent before broad rollout.

## Rollback

- Web: redeploy the prior immutable image tag. Do not roll back schema changes unless the migration has a tested down/compatibility path.
- Database: restore from managed PostgreSQL backup/PITR only under the incident runbook; preserve audit logs.
- Mobile stores: use staged/phased rollout halts and publish a fixed higher version; stores do not support arbitrary binary downgrade.
- Desktop: publish a corrected higher version. Do not disable signature verification.

## Secrets and ownership

Store signing material only in GitHub Actions secrets / protected environments or a dedicated signing service. Rotate credentials on suspected exposure. Never commit keystores, certificates, Apple API private keys, Tauri updater private keys, passwords, production database URLs or service-account JSON.
