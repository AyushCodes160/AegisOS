# Deploying Jarvis to the Windows laptop (RTX 3050) — step by step

This is the guide for moving Jarvis from the Mac to your Windows machine
**without any AI tools on the Windows side**. Work through it top to bottom.
If anything goes wrong, run `python -m jarvis doctor` — it tells you exactly
what to fix.

---

## 0. What you need first

- The Windows laptop (Windows 10 or 11).
- Your Anthropic API key (from <https://console.anthropic.com> → API Keys).
- About 15–20 minutes and an internet connection (for installs + model downloads).

---

## 1. Install Python 3.11

The voice/ML libraries (numpy 1.26, faster-whisper/CTranslate2, onnxruntime) do
**not** publish wheels for Python 3.13/3.14 yet, so you must use **3.11**.

```powershell
winget install Python.Python.3.11
```
(or download the 3.11 installer from <https://www.python.org/downloads/> and
**tick "Add python.exe to PATH"** during install).

Verify:
```powershell
py -3.11 --version      # should print Python 3.11.x
```

---

## 2. Install Git (to clone the repo) and get the code

```powershell
winget install Git.Git
git clone https://github.com/AyushCodes160/AegisOS.git
cd AegisOS
```
(Or copy the folder over from the Mac on a USB stick — just make sure you do
**not** copy the `.venv`, `models`, or `.env` folders; those are machine-specific
and get recreated here.)

---

## 3. Run the one-shot setup

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1
```

This will:
- create a Python 3.11 virtualenv in `.venv`,
- install every pinned dependency (including the Windows-only `pycaw` for volume),
- install the Playwright Chromium browser,
- download the wake-word and Piper voice models,
- copy `config.example.yaml` → `config.yaml` and `.env.example` → `.env`,
- run `jarvis doctor` at the end.

If the script can't find Python 3.11 it stops and tells you the exact `winget`
command to run.

---

## 4. Add your API key

Open `.env` in Notepad and set:
```
ANTHROPIC_API_KEY=sk-ant-...your key...
```
Save it. (`.env` is git-ignored — it never leaves this machine.)

---

## 5. Verify everything

```powershell
.\.venv\Scripts\Activate.ps1
python -m jarvis doctor --network
```

Read the table. You want green **PASS** rows. Expected notes on Windows:
- **STT device** should say *CUDA available* if your NVIDIA drivers are
  installed — that's the RTX 3050 doing fast speech-to-text. If it says CPU,
  see step 7.
- **Audio devices** should list your microphone. If not, check Windows mic
  privacy settings (Settings → Privacy → Microphone).
- Any **FAIL** row prints the exact fix. The most common one is a missing API
  key (step 4).

---

## 6. Try it — typed first, then voice

Typed (proves the brain + skills work, no mic needed):
```powershell
python -m jarvis text "what time is it"
python -m jarvis text "open Spotify and set volume to 30%"
```

With the on-screen HUD:
```powershell
python -m jarvis text --hud "open Discord and set the volume to 20 percent"
```

Full voice mode ("Hey Jarvis"):
```powershell
python -m jarvis run            # console
python -m jarvis run --hud      # with the overlay
```
Say **"Hey Jarvis"**, wait for *Listening…*, then speak a command. Ctrl-C quits.

---

## 7. GPU (RTX 3050) for fast speech-to-text — optional but recommended

faster-whisper uses your GPU automatically **if** CUDA is available. If
`jarvis doctor` shows STT on CPU and you want the GPU:

1. Install the latest **NVIDIA drivers** (GeForce Experience or nvidia.com).
2. faster-whisper needs the CUDA 12 runtime libraries (cuBLAS + cuDNN). Easiest:
   ```powershell
   pip install nvidia-cublas-cu12 nvidia-cudnn-cu12
   ```
3. Re-run `python -m jarvis doctor` — the **STT device** row should now say CUDA.

CPU still works fine (the `base` model is light); the GPU just makes it snappier.

---

## 8. Fixing app names / paths (the alias map)

If "open Discord" (or Chrome, Minecraft, etc.) doesn't launch, the install path
on your machine differs from the default. **You don't edit code** — open
`config.yaml`, find the `apps:` section, and fix the Windows path. For example:

```yaml
apps:
  discord:
    windows_launcher: "%LocalAppData%\\Discord\\Update.exe"
    windows_args: ["--processStart", "Discord.exe"]
  minecraft:
    windows: "%ProgramFiles(x86)%\\Minecraft Launcher\\MinecraftLauncher.exe"
```
Find an app's real path: Start menu → right-click the app → Open file location →
right-click the shortcut → Properties → copy the **Target**.

---

## 9. The Discord-channel-in-Chrome example

1. In Discord, enable **Developer Mode** (Settings → Advanced).
2. Right-click your server → **Copy Server ID**; right-click a channel →
   **Copy Channel ID**.
3. Put them in `config.yaml` under `web.discord.servers`:
   ```yaml
   web:
     discord:
       servers:
         myserver:
           guild_id: "PASTE_SERVER_ID"
           channels:
             general: "PASTE_CHANNEL_ID"
   ```
4. Make sure you're logged into Discord in Chrome once.
5. `python -m jarvis text "open Discord in Chrome and go to general in myserver"`

---

## Troubleshooting quick reference

| Symptom | Fix |
|---|---|
| `Python 3.11 not found` | `winget install Python.Python.3.11`, reopen the terminal |
| `No ANTHROPIC_API_KEY set` | Step 4 — put the key in `.env` |
| Volume command fails | `pip install pycaw comtypes` (setup does this; re-run if skipped) |
| Mic not detected | Windows mic privacy settings; `jarvis doctor` lists devices |
| STT on CPU, want GPU | Step 7 (NVIDIA drivers + CUDA libs) |
| App won't open | Fix its path in `config.yaml` `apps:` (step 8) |
| Wake word won't trigger | Speak clearly; or lower `voice.wake_word.threshold` in `config.yaml` |
| Jarvis can't talk | It falls back to the Windows SAPI voice automatically; check speakers |

**Whenever in doubt: `python -m jarvis doctor`.** It is your offline diagnostic.
