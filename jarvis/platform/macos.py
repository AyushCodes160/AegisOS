"""macOS implementation of the Platform interface.

Tested on the dev Mac. App launch uses `open -a`; volume uses AppleScript via
`osascript`.
"""
from __future__ import annotations

import logging
import subprocess
from typing import Any

from .base import ActionResult, Platform

log = logging.getLogger(__name__)


class MacOSPlatform(Platform):
    name = "macos"

    def open_app(self, alias: str, apps_config: dict[str, Any]) -> ActionResult:
        entry = apps_config.get(alias)
        # The macOS launch name is either a bare string or the "macos" key.
        if isinstance(entry, dict):
            app_name = entry.get("macos")
        elif isinstance(entry, str):
            app_name = entry
        else:
            app_name = None

        # Fall back to the alias itself (capitalized) so unconfigured apps can
        # still work if the alias happens to match the app name.
        target = app_name or alias.title()

        try:
            subprocess.run(
                ["open", "-a", target],
                check=True,
                capture_output=True,
                text=True,
                timeout=15,
            )
            return ActionResult(True, f"Opened {target}.")
        except subprocess.CalledProcessError as exc:
            return ActionResult(
                False,
                f"Could not open '{target}'. macOS says: "
                f"{(exc.stderr or '').strip() or 'application not found'}. "
                f"Check the alias map in config.yaml (apps.{alias}.macos).",
            )
        except (subprocess.TimeoutExpired, OSError) as exc:
            return ActionResult(False, f"Failed to launch '{target}': {exc}")

    def open_url(self, url: str, apps_config: dict[str, Any]) -> ActionResult:
        chrome = apps_config.get("chrome")
        chrome_name = chrome.get("macos") if isinstance(chrome, dict) else "Google Chrome"
        try:
            subprocess.run(
                ["open", "-a", chrome_name or "Google Chrome", url],
                check=True, capture_output=True, text=True, timeout=15,
            )
            return ActionResult(True, "Opened it in Chrome.")
        except Exception:
            # Fall back to the default browser so the URL still opens.
            try:
                subprocess.run(["open", url], check=True, timeout=15)
                return ActionResult(True, "Opened it in your browser.")
            except Exception as exc:
                return ActionResult(False, f"Couldn't open the browser: {exc}")

    def set_volume(self, percent: int) -> ActionResult:
        pct = self._clamp_percent(percent)
        # AppleScript volume is 0-100.
        try:
            subprocess.run(
                ["osascript", "-e", f"set volume output volume {pct}"],
                check=True,
                capture_output=True,
                text=True,
                timeout=10,
            )
            return ActionResult(True, f"Volume set to {pct}%.")
        except subprocess.CalledProcessError as exc:
            return ActionResult(
                False, f"Could not set volume: {(exc.stderr or '').strip()}"
            )
        except (subprocess.TimeoutExpired, OSError) as exc:
            return ActionResult(False, f"Failed to set volume: {exc}")
