# macOS and Windows desktop application shell

The desktop client uses Tauri 2. It packages a lightweight native window around the hosted PrepCompass application. macOS and Windows use the same application code and account system.

## Configure before building

1. Replace the example URL in `src-tauri/tauri.conf.json` with the production HTTPS web-app origin.
2. Install Rust and the platform build prerequisites.
3. From this directory, run `npm install`.
4. Generate and protect the Tauri updater signing key. Put the private key and password in GitHub Actions secrets; put only the public key in `tauri.conf.json`.
5. Build on macOS for `.app/.dmg`; sign and notarise with an Apple Developer identity.
6. Build on Windows for `.msi/.exe`; sign the installer with the Windows code-signing certificate.

## Updates

- Web features and content are delivered by the hosted service without requiring a desktop binary update.
- Native shell and plugin changes are delivered as signed Tauri updater artifacts.
- The updater manifest is attached to a GitHub Release as `latest.json`; clients verify the signature before applying an update.
- Never publish unsigned updates or commit updater private keys/certificates.
- Configure a release channel and minimum supported version before enabling forced updates.
