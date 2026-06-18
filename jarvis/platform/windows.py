"""Windows implementation of the Platform interface.

NOTE: this is written on macOS and CANNOT be tested here. It is therefore
deliberately defensive and verbose — every failure path returns a clear,
actionable message telling you exactly what to install or fix on the Windows
machine, because you won't have AI help there.

App launch handles the three shapes in the config alias map:
  * {"windows_launcher": "...", "windows_args": [...]}  — e.g. Discord's updater
  * {"windows": "C:\\path\\to\\app.exe"}                 — a direct path
  * "AppName"                                            — bare string fallback
Environment variables in paths (e.g. %LocalAppData%) are expanded at launch.

Volume uses pycaw (Windows Core Audio). Install on the Windows box with:
    pip install pycaw comtypes
(They're in requirements.txt behind a `sys_platform == "win32"` marker.)
"""
from __future__ import annotations

import logging
import os
import subprocess
from typing import Any

from .base import ActionResult, Platform

log = logging.getLogger(__name__)


class WindowsPlatform(Platform):
    name = "windows"

    def open_app(self, alias: str, apps_config: dict[str, Any]) -> ActionResult:
        entry = apps_config.get(alias)

        # --- Case 1: launcher + args (Discord's auto-updater, etc.) ---------
        if isinstance(entry, dict) and entry.get("windows_launcher"):
            launcher = os.path.expandvars(entry["windows_launcher"])
            args = [os.path.expandvars(a) for a in entry.get("windows_args", [])]
            if not os.path.exists(launcher):
                return ActionResult(
                    False,
                    f"Launcher for '{alias}' not found at: {launcher}. Is it "
                    f"installed? Fix the path in config.yaml (apps.{alias}.windows_launcher).",
                )
            return self._spawn([launcher, *args], alias)

        # --- Case 2: a direct path ------------------------------------------
        if isinstance(entry, dict) and entry.get("windows"):
            path = os.path.expandvars(entry["windows"])
            if not os.path.exists(path):
                return ActionResult(
                    False,
                    f"'{alias}' not found at: {path}. Install it or fix "
                    f"config.yaml (apps.{alias}.windows).",
                )
            return self._spawn([path], alias)

        # --- Case 3: bare string / fallback ---------------------------------
        target = entry if isinstance(entry, str) else alias
        # `start` resolves registered app names and Start-menu items.
        try:
            os.startfile(target)  # type: ignore[attr-defined]  # Windows-only
            return ActionResult(True, f"Opened {target}.")
        except OSError as exc:
            return ActionResult(
                False,
                f"Could not open '{target}': {exc}. Add an explicit path in "
                f"config.yaml under apps.{alias}.windows.",
            )

    def _spawn(self, cmd: list[str], alias: str) -> ActionResult:
        try:
            subprocess.Popen(cmd, close_fds=True)
            return ActionResult(True, f"Opened {alias}.")
        except OSError as exc:
            return ActionResult(False, f"Failed to launch '{alias}': {exc}")

    def open_url(self, url: str, apps_config: dict[str, Any]) -> ActionResult:
        chrome = apps_config.get("chrome")
        chrome_path = os.path.expandvars(chrome["windows"]) if isinstance(chrome, dict) and chrome.get("windows") else None
        if chrome_path and os.path.exists(chrome_path):
            try:
                subprocess.Popen([chrome_path, url], close_fds=True)
                return ActionResult(True, "Opened it in Chrome.")
            except OSError as exc:
                log.warning("chrome launch failed (%s); using default browser", exc)
        # Fall back to the default browser.
        try:
            os.startfile(url)  # type: ignore[attr-defined]  # Windows-only
            return ActionResult(True, "Opened it in your browser.")
        except OSError as exc:
            return ActionResult(False, f"Couldn't open the browser: {exc}")

    def set_volume(self, percent: int) -> ActionResult:
        pct = self._clamp_percent(percent)
        try:
            # Lazy import so the rest of the app runs without pycaw installed.
            from ctypes import cast, POINTER

            from comtypes import CLSCTX_ALL
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
        except ImportError:
            return ActionResult(
                False,
                "Volume control needs pycaw. Install it on Windows:\n"
                "    pip install pycaw comtypes",
            )
        try:
            devices = AudioUtilities.GetSpeakers()
            interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            volume = cast(interface, POINTER(IAudioEndpointVolume))
            # pycaw takes a scalar 0.0-1.0.
            volume.SetMasterVolumeLevelScalar(pct / 100.0, None)
            return ActionResult(True, f"Volume set to {pct}%.")
        except Exception as exc:  # COM errors are varied; surface them plainly
            return ActionResult(False, f"Could not set volume: {exc}")
