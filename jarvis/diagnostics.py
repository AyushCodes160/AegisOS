"""`jarvis doctor` — the self-diagnosing health check.

This is the single most important command for your workflow: you'll run it on
the Windows machine where you can't use AI tools, and it must tell you exactly
what is wrong and how to fix it. Every check therefore returns an *actionable*
message, not just PASS/FAIL.

Design rules:
  * Never crash. Every probe is wrapped; a broken probe reports FAIL, it does
    not take the whole report down.
  * Three severities: PASS (good), WARN (works but not ideal / not yet needed),
    FAIL (the app won't work until you fix this).
  * Exit code = number of FAILs, so scripts/CI can gate on it.
"""
from __future__ import annotations

import importlib
import os
import shutil
import sys
from dataclasses import dataclass

from . import paths, platform
from .config import ConfigError, load_config

PASS = "PASS"
WARN = "WARN"
FAIL = "FAIL"

# Minimum interpreter, and the range we actually publish/test wheels for.
MIN_PY = (3, 11)
TESTED_PY_MAX = (3, 12)  # 3.13/3.14 lack wheels for the ML stack today


@dataclass
class Check:
    name: str
    status: str
    detail: str


# --------------------------------------------------------------------------- #
# Individual probes — each returns a Check and never raises.
# --------------------------------------------------------------------------- #
def _check_python() -> Check:
    v = sys.version_info
    cur = f"{v.major}.{v.minor}.{v.micro}"
    if (v.major, v.minor) < MIN_PY:
        return Check(
            "Python version",
            FAIL,
            f"{cur} is too old. Need >= 3.11. Install Python 3.11 and recreate "
            "the venv (see scripts/setup_*).",
        )
    if (v.major, v.minor) > TESTED_PY_MAX:
        return Check(
            "Python version",
            WARN,
            f"{cur}: newer than the tested 3.11/3.12. The voice/ML wheels "
            "(numpy 1.26, ctranslate2, onnxruntime) may not install here. If "
            "voice deps fail below, recreate the venv with Python 3.11.",
        )
    return Check("Python version", PASS, cur)


def _check_os() -> Check:
    return Check("Operating system", PASS, platform.os_description())


def _check_venv() -> Check:
    in_venv = sys.prefix != getattr(sys, "base_prefix", sys.prefix)
    if in_venv:
        return Check("Virtual env", PASS, sys.prefix)
    return Check(
        "Virtual env",
        WARN,
        "Not running inside a virtualenv. Recommended: create one so the pinned "
        "deps don't collide with system Python (scripts/setup_* do this).",
    )


def _check_env_file() -> Check:
    if paths.ENV_FILE.exists():
        return Check(".env file", PASS, str(paths.ENV_FILE))
    return Check(
        ".env file",
        WARN,
        "Missing. Copy it:  cp .env.example .env  then add your ANTHROPIC_API_KEY.",
    )


def _check_config(cfg) -> list[Check]:
    checks: list[Check] = []
    if cfg.used_example:
        checks.append(
            Check(
                "config.yaml",
                WARN,
                "Using config.example.yaml (no local config.yaml found). Copy it: "
                "cp config.example.yaml config.yaml",
            )
        )
    else:
        checks.append(Check("config.yaml", PASS, str(cfg.source_path)))
    checks.append(Check("Brain provider", PASS, cfg.brain.provider))
    return checks


def _check_api_key(cfg) -> Check:
    if cfg.brain.provider != "claude":
        return Check(
            "ANTHROPIC_API_KEY",
            PASS,
            "Not required (brain.provider is 'ollama').",
        )
    key = cfg.anthropic_api_key
    if not key:
        return Check(
            "ANTHROPIC_API_KEY",
            FAIL,
            "Not set. brain.provider is 'claude' but no key found. Add it to .env: "
            "ANTHROPIC_API_KEY=sk-ant-...  (get one at console.anthropic.com).",
        )
    if not key.startswith("sk-ant-"):
        return Check(
            "ANTHROPIC_API_KEY",
            WARN,
            "Set, but doesn't look like an Anthropic key (expected 'sk-ant-...').",
        )
    return Check("ANTHROPIC_API_KEY", PASS, f"set ({key[:10]}…, {len(key)} chars)")


def _dist_name(pip_name: str) -> str:
    """'pywebview==5.1' -> 'pywebview'."""
    for sep in ("==", ">=", "<=", "~=", ">", "<"):
        if sep in pip_name:
            return pip_name.split(sep, 1)[0].strip()
    return pip_name.strip()


def _dist_version(pip_name: str, mod) -> str:
    """Best-effort version string: module.__version__, else installed dist metadata."""
    ver = getattr(mod, "__version__", None)
    if ver:
        return str(ver)
    try:
        from importlib.metadata import version

        return version(_dist_name(pip_name))
    except Exception:
        return "installed"


def _check_skills() -> Check:
    """Confirm the skill plugin system loads at least the built-in skills."""
    try:
        from .skills.base import SkillRegistry

        registry = SkillRegistry.discover()
    except Exception as exc:
        return Check("Skills", FAIL, f"Skill discovery failed: {exc}")
    if len(registry) == 0:
        return Check("Skills", WARN, "No skills loaded (jarvis/skills/builtin is empty?).")
    return Check("Skills", PASS, f"{len(registry)} loaded: {', '.join(registry.names())}")


def _probe_import(label: str, module: str, pip_name: str, severity: str) -> Check:
    """Import a module; report its version, or how to install it on failure."""
    try:
        mod = importlib.import_module(module)
    except Exception as exc:  # ImportError or a broken/ABI-mismatched build
        return Check(
            label,
            severity,
            f"Cannot import '{module}': {exc}. Install with: pip install "
            f"'{pip_name}' (or re-run scripts/setup_*).",
        )
    return Check(label, PASS, _dist_version(pip_name, mod))


def _check_numpy() -> Check:
    try:
        import numpy
    except Exception as exc:
        return Check(
            "numpy",
            WARN,
            f"Cannot import: {exc}. Needed for the voice stack (Phase 5). "
            "pip install 'numpy==1.26.4'.",
        )
    if numpy.__version__.startswith("2."):
        return Check(
            "numpy",
            WARN,
            f"{numpy.__version__}: faster-whisper/openWakeWord want numpy 1.x. "
            "Pin: pip install 'numpy==1.26.4'.",
        )
    return Check("numpy", PASS, numpy.__version__)


def _check_audio_devices() -> Check:
    try:
        import sounddevice as sd
    except Exception as exc:
        return Check(
            "Audio devices",
            WARN,
            f"sounddevice not importable: {exc}. Needed for the mic (Phase 5). "
            "macOS: pip install sounddevice. Windows: same (bundles PortAudio).",
        )
    try:
        devices = sd.query_devices()
        inputs = [d for d in devices if d.get("max_input_channels", 0) > 0]
        if not inputs:
            return Check(
                "Audio devices",
                WARN,
                "No input (microphone) devices found. Check OS sound settings / "
                "mic permissions.",
            )
        default_in = sd.default.device[0]
        return Check(
            "Audio devices",
            PASS,
            f"{len(inputs)} input device(s); default index={default_in}.",
        )
    except Exception as exc:
        return Check("Audio devices", WARN, f"Could not query devices: {exc}")


def _check_stt_device(cfg) -> Check:
    """Report which device faster-whisper will use (CUDA on the RTX 3050, else CPU)."""
    want = cfg.voice.stt.device
    try:
        import ctranslate2  # the engine faster-whisper runs on

        cuda = ctranslate2.get_cuda_device_count()
    except Exception as exc:
        return Check(
            "STT device",
            WARN,
            f"Cannot probe CTranslate2 ({exc}). Will fall back to CPU at runtime. "
            "Needed for STT (Phase 5).",
        )
    if want == "cuda" and cuda == 0:
        return Check(
            "STT device",
            WARN,
            "config requests CUDA but no CUDA device detected. On the RTX 3050, "
            "install NVIDIA drivers + CUDA-enabled ctranslate2. Will use CPU.",
        )
    if cuda > 0:
        return Check("STT device", PASS, f"CUDA available ({cuda} GPU). Fast STT.")
    return Check(
        "STT device",
        PASS,
        "CPU (no CUDA). Expected on the Mac; int8 keeps it light.",
    )


def _check_ffmpeg() -> Check:
    if shutil.which("ffmpeg"):
        return Check("ffmpeg", PASS, shutil.which("ffmpeg"))
    return Check(
        "ffmpeg",
        WARN,
        "Not on PATH. Not required for live mic capture, but handy for audio "
        "files. macOS: brew install ffmpeg. Windows: winget install ffmpeg.",
    )


def _check_anthropic_network(cfg) -> Check:
    """Optional live API check (only when --network is passed). Cheap call."""
    if cfg.brain.provider != "claude":
        return Check("Anthropic API", PASS, "Skipped (provider is 'ollama').")
    if not cfg.anthropic_api_key:
        return Check("Anthropic API", FAIL, "No API key to test with.")
    try:
        import anthropic

        client = anthropic.Anthropic(api_key=cfg.anthropic_api_key)
        client.messages.create(
            model=cfg.brain.claude.model,
            max_tokens=8,
            messages=[{"role": "user", "content": "ping"}],
        )
        return Check("Anthropic API", PASS, f"Reachable; model '{cfg.brain.claude.model}' OK.")
    except Exception as exc:
        return Check(
            "Anthropic API",
            FAIL,
            f"Call failed: {exc}. Check the key, the model id "
            f"('{cfg.brain.claude.model}'), and your network.",
        )


def _check_ollama_network(cfg) -> Check:
    if cfg.brain.provider != "ollama":
        return Check("Ollama", PASS, "Skipped (provider is 'claude').")
    host = cfg.ollama_host_env or cfg.brain.ollama.host
    try:
        import requests

        resp = requests.get(f"{host}/api/tags", timeout=3)
        resp.raise_for_status()
        models = [m["name"] for m in resp.json().get("models", [])]
        have = cfg.brain.ollama.model in models or any(
            m.startswith(cfg.brain.ollama.model) for m in models
        )
        if not have:
            return Check(
                "Ollama",
                WARN,
                f"Reachable at {host} but model '{cfg.brain.ollama.model}' not "
                f"pulled. Run: ollama pull {cfg.brain.ollama.model}",
            )
        return Check("Ollama", PASS, f"Reachable at {host}; model present.")
    except Exception as exc:
        return Check(
            "Ollama",
            FAIL,
            f"Cannot reach Ollama at {host}: {exc}. Start it (`ollama serve`) or "
            "switch brain.provider back to 'claude'.",
        )


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #
def run_checks(network: bool = False) -> list[Check]:
    """Run every probe and return the collected results."""
    checks: list[Check] = [
        _check_python(),
        _check_os(),
        _check_venv(),
        _check_env_file(),
    ]

    # Config is special: if it can't load, most later checks are meaningless.
    try:
        cfg = load_config()
    except ConfigError as exc:
        checks.append(Check("config.yaml", FAIL, str(exc)))
        return checks

    checks.extend(_check_config(cfg))
    checks.append(_check_api_key(cfg))
    checks.append(_check_skills())

    # Core deps (text pipeline, Phases 1-4) — missing = FAIL.
    checks.append(_probe_import("anthropic", "anthropic", "anthropic==0.39.0", FAIL))
    checks.append(_probe_import("python-dotenv", "dotenv", "python-dotenv==1.0.1", FAIL))
    checks.append(_probe_import("PyYAML", "yaml", "PyYAML==6.0.2", FAIL))
    checks.append(_probe_import("requests", "requests", "requests==2.32.3", FAIL))
    checks.append(_probe_import("rich", "rich", "rich==13.7.1", FAIL))

    # Voice/web deps (Phases 5-6) — missing = WARN (not blocking earlier phases).
    checks.append(_check_numpy())
    checks.append(_probe_import("faster-whisper", "faster_whisper", "faster-whisper==1.0.3", WARN))
    checks.append(_probe_import("openWakeWord", "openwakeword", "openwakeword==0.6.0", WARN))
    checks.append(_probe_import("onnxruntime", "onnxruntime", "onnxruntime==1.18.1", WARN))
    checks.append(_probe_import("piper-tts", "piper", "piper-tts==1.2.0", WARN))
    checks.append(_probe_import("playwright", "playwright", "playwright==1.44.0", WARN))
    checks.append(_probe_import("pywebview (HUD)", "webview", "pywebview==5.1", WARN))

    # Runtime environment probes.
    checks.append(_check_audio_devices())
    checks.append(_check_stt_device(cfg))
    checks.append(_check_ffmpeg())

    # Live network checks only on request (they cost a token / hit the network).
    if network:
        checks.append(_check_anthropic_network(cfg))
        checks.append(_check_ollama_network(cfg))
    else:
        checks.append(
            Check(
                "Network checks",
                PASS,
                "Skipped. Re-run with `jarvis doctor --network` to test the "
                "Anthropic/Ollama connection live.",
            )
        )

    return checks


def render(checks: list[Check]) -> int:
    """Pretty-print the report. Returns the number of FAILs (process exit code)."""
    fails = sum(c.status == FAIL for c in checks)
    warns = sum(c.status == WARN for c in checks)

    try:
        from rich.console import Console
        from rich.table import Table

        console = Console()
        table = Table(title="Jarvis Doctor", show_lines=False, header_style="bold")
        table.add_column("Check", style="bold", no_wrap=True)
        table.add_column("Status", no_wrap=True)
        table.add_column("Detail", overflow="fold")
        style = {PASS: "green", WARN: "yellow", FAIL: "red"}
        glyph = {PASS: "PASS ✓", WARN: "WARN !", FAIL: "FAIL ✗"}
        for c in checks:
            table.add_row(c.name, f"[{style[c.status]}]{glyph[c.status]}[/]", c.detail)
        console.print(table)
        if fails:
            console.print(f"[red bold]{fails} blocking problem(s).[/] Fix the FAIL rows above.")
        elif warns:
            console.print(f"[yellow]{warns} warning(s).[/] Safe to proceed for now.")
        else:
            console.print("[green bold]All checks passed.[/]")
    except Exception:  # plain-text fallback if rich is the thing that's broken
        for c in checks:
            print(f"[{c.status}] {c.name}: {c.detail}")
        print(f"\n{fails} failure(s), {warns} warning(s).")

    return fails


def doctor(network: bool = False) -> int:
    """Entry point used by the CLI. Returns a process exit code."""
    return render(run_checks(network=network))
