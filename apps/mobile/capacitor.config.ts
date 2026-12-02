import type { CapacitorConfig } from "@capacitor/cli";

const appUrl = process.env.PREPCOMPASS_APP_URL;
if (!appUrl && process.env.CI === "true") {
  throw new Error("PREPCOMPASS_APP_URL must be set when building a store release.");
}

const config: CapacitorConfig = {
  appId: "in.prepcompass.app",
  appName: "PrepCompass",
  webDir: "www",
  server: appUrl ? { url: appUrl, cleartext: false } : undefined,
  ios: {
    contentInset: "automatic",
    preferredContentMode: "mobile"
  },
  android: {
    allowMixedContent: false
  }
};

export default config;
