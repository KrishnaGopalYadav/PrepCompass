# Android, iPhone and iPad application shell

The mobile client uses Capacitor 7 to package the shared, responsive PrepCompass web experience. iPhone and iPad are delivered as one universal iOS/iPadOS app target; Android phone and tablet use one Android app target.

## Local setup

1. Install Node.js 20+ and the platform toolchains (Android Studio for Android; Xcode on macOS for iOS/iPadOS).
2. From this directory, install dependencies: `npm install`.
3. Set `PREPCOMPASS_APP_URL` to the HTTPS production web-app origin (for example, your eventual `https://app.your-domain`).
4. Add platform projects once: `npx cap add android` and `npx cap add ios`.
5. Run `npm run sync`, then open the native projects with `npm run open:android` or `npm run open:ios`.

The checked-in `www` page is a safe build-time placeholder. Store builds must set PREPCOMPASS_APP_URL and load the deployed HTTPS application; never ship the placeholder.

## Release and update rules

- Web content and API changes deploy centrally. Connected clients receive the updated experience on their next navigation/reload.
- Native code, permissions, plugins, SDK upgrades and app-shell fixes require a new signed store binary.
- Android updates are published through Google Play tracks (internal, closed, production).
- iOS/iPadOS updates are published through App Store Connect/TestFlight.
- Do not attempt to silently replace native binaries outside the stores. Respect store review and user update settings.
- Keep a minimum supported app version in the platform release endpoint; use it to require an update only for security or compatibility reasons.
