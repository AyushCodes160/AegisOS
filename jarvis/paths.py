"""Filesystem locations Jarvis uses, resolved once and reused.

Keeping this in one place means the rest of the code never hard-codes a path,
which is what lets the same source tree behave correctly on both machines.
"""
from __future__ import annotations

from pathlib import Path

# The repository root = the folder that contains this package.
#   .../AegisOS/jarvis/paths.py  ->  PROJECT_ROOT = .../AegisOS
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent

# Local (git-ignored) config + secrets, with committed examples as fallback.
CONFIG_FILE: Path = PROJECT_ROOT / "config.yaml"
CONFIG_EXAMPLE_FILE: Path = PROJECT_ROOT / "config.example.yaml"
ENV_FILE: Path = PROJECT_ROOT / ".env"
ENV_EXAMPLE_FILE: Path = PROJECT_ROOT / ".env.example"

# Downloaded models (Piper voices, openWakeWord, whisper caches) live here.
MODELS_DIR: Path = PROJECT_ROOT / "models"

# Rotating log files.
LOGS_DIR: Path = PROJECT_ROOT / "logs"


def ensure_runtime_dirs() -> None:
    """Create the writable directories the app expects. Safe to call repeatedly."""
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
