# Preview 0.1 installable sample builds

The workflow `.github/workflows/preview-installable-builds.yml` creates temporary GitHub Actions artifacts for validation. It does not publish a public release or deploy an environment.

## Required input

Run **Build Preview 0.1 installable samples** with `workflow_dispatch` and provide `app_url` as the HTTPS origin of the isolated staging web application.

The workflow rejects localhost and non-HTTPS URLs so a distributable binary cannot silently point at a developer's machine. The staging API must already be deployed, reachable from the internet, configured with HTTPS, secure cookies and exact CORS origins, and seeded only with synthetic validation data.

## Artifacts produced

| Artifact | Output | Validation target |
|---|---|---|
| Android | Debug APK | Install on a physical Android phone/tablet; debug-key signed, not Play Store signed |
| iOS/iPadOS | Simulator `.app` ZIP | Install in iPhone and iPad simulators only; not a physical-device IPA |
| macOS | DMG | Unsigned local validation installer; Gatekeeper warning expected |
| Windows | MSI and NSIS EXE | Unsigned local validation installers; SmartScreen warning expected |

The iPhone/iPad simulator build is universal for the configured Capacitor app. A physical iPhone/iPad IPA requires an Apple Developer team, distribution/development certificate and matching provisioning profile. Those credentials are intentionally not fabricated or stored in source control.

The Android debug APK is installable for local testing but is not a production or Play Store release. macOS and Windows installers are unsigned and must never be represented as trusted production installers. Tauri updater artifact generation is disabled for this unsigned sample workflow.

## Download and retention

Artifacts are attached to the completed workflow run and retained for 30 days. Each artifact includes a SHA-256 checksum. These are temporary validation outputs, not permanent release downloads.

## Manual run

1. Confirm the staging environment has passed its own smoke and security checks.
2. Open GitHub Actions → **Build Preview 0.1 installable samples** → Run workflow.
3. Enter the HTTPS staging web URL (not the API URL).
4. Wait for all platform jobs to pass.
5. Download the artifacts and verify checksums before installation.
6. Test registration/login, exam selection, planner, syllabus, study log, PYQ review, mock assessment, current affairs, app resume and session persistence.
7. Record OS/device model, app version, test account fixture, screenshots, failures and date in the validation feedback template.

## Release gate

Do not create a GitHub prerelease or distribute these files to external testers until Phase 1–2 acceptance has been recorded as passed. Do not promote these unsigned samples to stores or production. Signed Android, iOS/iPadOS, macOS and Windows release pipelines are separate owner-controlled tasks.
