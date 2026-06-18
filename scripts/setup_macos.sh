#!/usr/bin/env bash
# =============================================================================
# AegisOS / Jarvis — one-shot macOS setup
#   - creates a Python 3.11 virtualenv (.venv)
#   - installs pinned dependencies
#   - downloads the Playwright browser + voice models (best-effort)
#   - runs `jarvis doctor` to verify
#
# Usage:   bash scripts/setup_macos.sh
# Safe to re-run.
# =============================================================================
set -euo pipefail

cd "$(dirname "$0")/.."   # repo root
echo "==> AegisOS setup (macOS) in: $(pwd)"

# --- 1. Pick a Python 3.11 interpreter --------------------------------------
# The ML wheels (numpy 1.26, ctranslate2, onnxruntime) don't ship for 3.13/3.14
# yet, so we insist on 3.11 for a reliable install.
PYBIN=""
for cand in python3.11 python3.12; do
  if command -v "$cand" >/dev/null 2>&1; then PYBIN="$cand"; break; fi
done
if [ -z "$PYBIN" ]; then
  echo "ERROR: Python 3.11 not found."
  echo "Fix:   brew install python@3.11"
  echo "       then re-run this script."
  exit 1
fi
echo "==> Using $($PYBIN --version) at $(command -v $PYBIN)"

# --- 2. Virtualenv ----------------------------------------------------------
if [ ! -d ".venv" ]; then
  "$PYBIN" -m venv .venv
  echo "==> Created .venv"
fi
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip wheel >/dev/null
echo "==> pip upgraded"

# --- 3. Dependencies --------------------------------------------------------
echo "==> Installing pinned dependencies (this can take a few minutes)..."
pip install -r requirements.txt

# --- 4. Playwright browser (for the Discord-in-Chrome web skill) ------------
echo "==> Installing Playwright Chromium..."
python -m playwright install chromium || \
  echo "WARN: playwright browser install failed; web skill (Phase 6) may not work yet."

# --- 5. Voice models (best-effort; full handling lands in Phase 5) ----------
echo "==> Downloading wake-word models..."
python - <<'PY' || echo "WARN: wake-word model download skipped (deps not ready)."
try:
    import openwakeword.utils as u
    u.download_models()
    print("    openWakeWord models ready.")
except Exception as e:
    print(f"    skipped: {e}")
PY

# --- 5b. Piper TTS voice (best-effort; OS voice `say` is the fallback) -------
echo "==> Downloading Piper voice (en_US-lessac-medium)..."
VOICE_DIR="models/piper"
mkdir -p "$VOICE_DIR"
PIPER_BASE="https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium"
for f in en_US-lessac-medium.onnx en_US-lessac-medium.onnx.json; do
  if [ ! -f "$VOICE_DIR/$f" ]; then
    curl -fsSL "$PIPER_BASE/$f" -o "$VOICE_DIR/$f" \
      || echo "WARN: couldn't fetch $f; Jarvis will use the macOS 'say' voice."
  fi
done

# --- 6. Local config + secrets ----------------------------------------------
[ -f config.yaml ] || { cp config.example.yaml config.yaml; echo "==> Created config.yaml from example"; }
[ -f .env ]        || { cp .env.example .env;               echo "==> Created .env (ADD YOUR ANTHROPIC_API_KEY!)"; }

# --- 7. Verify --------------------------------------------------------------
echo "==> Running diagnostics..."
python -m jarvis doctor || true

echo
echo "Done. Next:"
echo "  1) Edit .env and set ANTHROPIC_API_KEY"
echo "  2) source .venv/bin/activate"
echo "  3) python -m jarvis doctor --network   # confirm the API works"
