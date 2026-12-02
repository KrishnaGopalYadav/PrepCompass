"""Public platform release metadata used by web/PWA clients and native shells."""
from __future__ import annotations

import os
from fastapi import APIRouter

router = APIRouter(prefix="/api/platform", tags=["platform"])


@router.get("/release")
def release_metadata():
    """Return compatibility metadata; native binary updates remain store-managed."""
    return {
        "app_version": os.getenv("APP_VERSION", "0.3.0"),
        "minimum_supported_version": os.getenv("MINIMUM_SUPPORTED_APP_VERSION", "0.1.0"),
        "release_channel": os.getenv("RELEASE_CHANNEL", "stable"),
        "release_notes_url": os.getenv("RELEASE_NOTES_URL") or None,
        "delivery": {
            "web": "automatic_on_deploy",
            "pwa": "service_worker_refresh",
            "android": "google_play",
            "ios_ipados": "apple_app_store",
            "macos": "signed_notarized_release",
            "windows": "signed_desktop_release",
        },
    }
}
