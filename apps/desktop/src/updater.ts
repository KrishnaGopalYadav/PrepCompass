import { check } from "@tauri-apps/plugin-updater";
import { relaunch } from "@tauri-apps/plugin-process";

/** Call from an explicit "Check for updates" action in the desktop settings UI. */
export async function checkForDesktopUpdate() {
  const update = await check();
  if (!update) return { available: false as const };
  return {
    available: true as const,
    version: update.version,
    install: async () => {
      await update.downloadAndInstall();
      await relaunch();
    }
  };
}
