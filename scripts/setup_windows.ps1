# =============================================================================
# AegisOS / Jarvis - one-shot Windows setup (PowerShell)
#   - creates a Python 3.11 virtualenv (.venv)
#   - installs pinned dependencies
#   - installs the Playwright browser + voice models (best-effort)
#   - runs `jarvis doctor` to verify
#
# Usage (from the repo root, in PowerShell):
#     powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1
#
# This is the script you'll run on the RTX 3050 laptop. It is written to be
# self-explaining: if something is missing it tells you the exact fix.
# Safe to re-run.
# =============================================================================
$ErrorActionPreference = "Stop"

# Move to repo root (parent of this script's folder).
Set-Location (Split-Path -Parent $PSScriptRoot)
Write-Host "==> AegisOS setup (Windows) in: $(Get-Location)"

# --- 1. Find a Python 3.11 interpreter --------------------------------------
# The voice/ML wheels don't ship for 3.13/3.14 yet, so we require 3.11.
$pyBin = $null
# Prefer the 'py' launcher, which can target a specific version.
if (Get-Command py -ErrorAction SilentlyContinue) {
  try { py -3.11 --version *> $null; $pyBin = @("py", "-3.11") } catch {}
}
if (-not $pyBin) {
  foreach ($cand in @("python3.11", "python")) {
    if (Get-Command $cand -ErrorAction SilentlyContinue) {
      $ver = & $cand --version 2>&1
      if ($ver -match "3\.11") { $pyBin = @($cand); break }
    }
  }
}
if (-not $pyBin) {
  Write-Host "ERROR: Python 3.11 not found." -ForegroundColor Red
  Write-Host "Fix:   winget install Python.Python.3.11"
  Write-Host "       (or download from https://www.python.org/downloads/), then re-run."
  exit 1
}
Write-Host "==> Using Python: $($pyBin -join ' ')"

# --- 2. Virtualenv ----------------------------------------------------------
if (-not (Test-Path ".venv")) {
  & $pyBin[0] $pyBin[1..($pyBin.Length-1)] -m venv .venv
  Write-Host "==> Created .venv"
}
$venvPy = Join-Path (Get-Location) ".venv\Scripts\python.exe"
& $venvPy -m pip install --upgrade pip wheel | Out-Null
Write-Host "==> pip upgraded"

# --- 3. Dependencies --------------------------------------------------------
Write-Host "==> Installing pinned dependencies (this can take a few minutes)..."
& $venvPy -m pip install -r requirements.txt

# --- 4. (Optional) CUDA note ------------------------------------------------
# faster-whisper auto-uses the GPU if a CUDA-enabled CTranslate2 + NVIDIA
# drivers are present. The default pip wheel is CPU-capable; for GPU STT on the
# RTX 3050, install recent NVIDIA drivers + CUDA 12 runtime. `jarvis doctor`
# reports whether CUDA was detected.

# --- 5. Playwright browser (Discord-in-Chrome web skill) --------------------
Write-Host "==> Installing Playwright Chromium..."
try { & $venvPy -m playwright install chromium }
catch { Write-Host "WARN: playwright browser install failed; web skill (Phase 6) may not work yet." -ForegroundColor Yellow }

# --- 6. Voice models (best-effort; full handling lands in Phase 5) ----------
Write-Host "==> Downloading wake-word models..."
$wwScript = @"
try:
    import openwakeword.utils as u
    u.download_models()
    print('    openWakeWord models ready.')
except Exception as e:
    print(f'    skipped: {e}')
"@
try { $wwScript | & $venvPy - } catch { Write-Host "WARN: wake-word model download skipped." -ForegroundColor Yellow }

# --- 6b. Piper TTS voice (best-effort; Windows SAPI voice is the fallback) ---
Write-Host "==> Downloading Piper voice (en_US-lessac-medium)..."
$voiceDir = "models\piper"
New-Item -ItemType Directory -Force -Path $voiceDir | Out-Null
$piperBase = "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium"
foreach ($f in @("en_US-lessac-medium.onnx", "en_US-lessac-medium.onnx.json")) {
  $dest = Join-Path $voiceDir $f
  if (-not (Test-Path $dest)) {
    try { Invoke-WebRequest -Uri "$piperBase/$f" -OutFile $dest -UseBasicParsing }
    catch { Write-Host "WARN: couldn't fetch $f; Jarvis will use the Windows SAPI voice." -ForegroundColor Yellow }
  }
}

# --- 7. Local config + secrets ----------------------------------------------
if (-not (Test-Path "config.yaml")) { Copy-Item config.example.yaml config.yaml; Write-Host "==> Created config.yaml from example" }
if (-not (Test-Path ".env"))        { Copy-Item .env.example .env;             Write-Host "==> Created .env (ADD YOUR ANTHROPIC_API_KEY!)" -ForegroundColor Yellow }

# --- 8. Verify --------------------------------------------------------------
Write-Host "==> Running diagnostics..."
try { & $venvPy -m jarvis doctor } catch {}

Write-Host ""
Write-Host "Done. Next:" -ForegroundColor Green
Write-Host "  1) Edit .env and set ANTHROPIC_API_KEY"
Write-Host "  2) .\.venv\Scripts\Activate.ps1"
Write-Host "  3) python -m jarvis doctor --network   # confirm the API works"
