"""OS detection and the per-platform implementation factory.

Only detection lives here in Phase 1 (the diagnostics command needs it). The
concrete app-launching / volume / etc. implementations land in Phase 4 as
`macos.py` and `windows.py`, both satisfying the same `base.PlatformBase`
interface so the rest of the app never branches on OS.

Note: this package is named `platform`, which shadows the stdlib module *within
this package only*. We import the stdlib explicitly below to avoid ambiguity.
"""
from __future__ import annotations

import platform as _stdlib_platform
import sys

OS_MACOS = "macos"
OS_WINDOWS = "windows"
OS_LINUX = "linux"
OS_UNKNOWN = "unknown"


def current_os() -> str:
    """Return one of the OS_* constants for the machine we're running on."""
    p = sys.platform
    if p == "darwin":
        return OS_MACOS
    if p.startswith("win"):
        return OS_WINDOWS
    if p.startswith("linux"):
        return OS_LINUX
    return OS_UNKNOWN


def is_macos() -> bool:
    return current_os() == OS_MACOS


def is_windows() -> bool:
    return current_os() == OS_WINDOWS


def is_apple_silicon() -> bool:
    """True on M-series Macs (arm64). Used to pick CPU compute settings."""
    return is_macos() and _stdlib_platform.machine().lower() in ("arm64", "aarch64")


def os_description() -> str:
    """Human-readable one-liner for diagnostics, e.g. 'macOS 15.5 (arm64)'."""
    machine = _stdlib_platform.machine()
    if is_macos():
        return f"macOS {_stdlib_platform.mac_ver()[0]} ({machine})"
    if is_windows():
        return f"Windows {_stdlib_platform.release()} ({machine})"
    return f"{_stdlib_platform.system()} {_stdlib_platform.release()} ({machine})"


def get_platform():
    """Return the Platform implementation for the current OS.

    Raises a clear error on unsupported systems rather than half-working."""
    if is_macos():
        from .macos import MacOSPlatform

        return MacOSPlatform()
    if is_windows():
        from .windows import WindowsPlatform

        return WindowsPlatform()
    raise RuntimeError(
        f"Unsupported OS: {current_os()}. Jarvis supports macOS and Windows. "
        "Linux is not implemented (add jarvis/platform/linux.py to extend it)."
    )
