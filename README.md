# Jarvis (AegisOS)

A lightweight, cross-platform, **voice-controlled desktop assistant**. Say
*"Hey Jarvis, open Discord and set volume to 30%"* and it does it.

Built on a MacBook (M3 Pro, 8 GB) and designed to deploy unchanged to a Windows
laptop with an RTX 3050 — **without any AI tools on the Windows side**. To make
that possible, the app is self-diagnosing (`jarvis doctor`), every dependency is
version-pinned, and there is a one-shot setup script per OS.

> **Status:** all phases built. Typed + voice pipelines, skills, platform layer,
> the HUD, and the Discord-in-Chrome example are in. See the roadmap at the
> bottom and **[WINDOWS_SETUP.md](WINDOWS_SETUP.md)** for deploying to the
> RTX 3050 laptop.

---

## Why it's built this way

| Concern | Decision |
| --- | --- |
| 8 GB RAM on the Mac | Cloud brain (Claude API) by default; tiny local voice models |
| No debugging on Windows | `jarvis doctor` diagnoses everything with **actionable** messages |
| Two machines, same code | Pinned deps, `.env` for keys (no login), per-OS setup scripts |
| GPU on Windows, CPU on Mac | faster-whisper auto-selects CUDA / CPU-int8 and logs the choice |
| Easy to extend | Skills are one-file plugins; adding a capability edits no core code |

## Architecture (target)

```
voice in ─► wake word ─► STT ─┐
                              ├─► COMMAND BUS ─► BRAIN ─► SKILLS ─► PLATFORM
typed in ─────────────────────┘   (text)      (Claude/    (plugins)  (macos/
                                               Ollama)               windows)
                                   └──────────► TTS ─► voice out
```
Typed input, push-to-talk, and the wake word all feed the **same** pipeline, so
testing the typed path (`jarvis text "..."`) exercises everything.

## Requirements

- **Python 3.11** (the voice/ML wheels don't ship for 3.13/3.14 yet — the setup
  scripts enforce this).
- An Anthropic API key in `.env` (`ANTHROPIC_API_KEY`).

## Quickstart

### macOS
```bash
bash scripts/setup_macos.sh      # venv + deps + models + doctor
source .venv/bin/activate
# edit .env -> add ANTHROPIC_API_KEY
python -m jarvis doctor --network
```

### Windows (the RTX 3050 laptop)
```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1
.\.venv\Scripts\Activate.ps1
# edit .env -> add ANTHROPIC_API_KEY
python -m jarvis doctor --network
```

## The `doctor` command (your Windows lifeline)

```bash
python -m jarvis doctor            # full health check, no network calls
python -m jarvis doctor --network  # also tests the live Anthropic/Ollama call
```
It checks the Python version, OS/arch, virtualenv, `.env` + API key, config
validity, every dependency, audio devices, and whether CUDA is available for
STT — and for anything wrong, it prints the exact command to fix it. Exit code
equals the number of blocking failures.

Other commands available today:
```bash
python -m jarvis config    # print the resolved configuration (secret masked)
python -m jarvis version   # version + OS
```

## HUD overlay

A frameless, always-on-top, transparent on-screen HUD (pywebview) shows the
assistant's state, live caption, and recent actions. See it now:

```bash
python -m jarvis hud --demo    # scripted walkthrough of all states
python -m jarvis hud           # just show it idle
```

Your code drives it through three thread-safe methods on `jarvis.ui.JarvisOverlay`
that map 1:1 onto the HTML's JS hooks:

| Python | JS hook | Purpose |
| --- | --- | --- |
| `set_state(state)` | `setState` | `idle` / `listening` / `thinking` / `speaking` |
| `say(text)` | `setLive` | live caption text |
| `log_action(action, detail)` | `log` | append an action line |

The overlay loads `jarvis/ui/jarvis-hud.html`; if that's absent it falls back to
the bundled `jarvis-hud.example.html`, which documents the exact JS contract.

## Configuration

Everything you'd tweak per-machine lives in `config.yaml` (copied from
`config.example.yaml`; git-ignored) — model choices, the per-OS **app alias map**
(launch names/paths), audio device, and the Discord server/channel IDs for the
web-automation example. Secrets live in `.env`. **No code changes** needed to
add an app or point at a different Discord server.

## Project layout

```
AegisOS/
├── jarvis/
│   ├── cli.py            # `jarvis ...` entry point
│   ├── config.py         # typed config from config.yaml + .env
│   ├── diagnostics.py    # `jarvis doctor`
│   ├── logging_setup.py
│   ├── paths.py
│   ├── platform/         # OS detection now; macos.py/windows.py in Phase 4
│   ├── brain/            # Phase 2
│   ├── skills/           # Phase 3
│   ├── voice/            # Phase 5
│   └── ui/               # HUD overlay (pywebview bridge + HTML)
├── scripts/
│   ├── setup_macos.sh
│   └── setup_windows.ps1
├── tests/
├── config.example.yaml
├── .env.example
├── requirements.txt      # pinned
└── pyproject.toml
```

## Development

```bash
pip install -r requirements.txt
pytest                    # run the test suite
```

## Using it

```bash
python -m jarvis text "open Discord and set volume to 30%"   # typed pipeline
python -m jarvis text --hud "search youtube for lofi"        # + on-screen HUD
python -m jarvis run                                         # voice: "Hey Jarvis"
python -m jarvis run --hud                                   # voice + HUD
```
Skills available out of the box: `get_time`, `open_app`, `set_volume`,
`web_search`, `open_discord_channel`. Add one by dropping a file in
`jarvis/skills/builtin/`.

## Roadmap

- [x] **Phase 1** — scaffold, config, diagnostics, setup scripts
- [x] **Phase 2** — command bus + Claude brain (typed pipeline)
- [x] **Phase 3** — skills plugin system + starter skills
- [x] **Phase 4** — platform layer (macOS + Windows parity, written/defensive)
- [x] **Phase 5** — voice I/O (wake word, STT, TTS, capture)
- [x] **Phase 6** — web automation (Discord-channel-in-Chrome)
- [x] **Phase 7** — tests, [Windows deployment guide](WINDOWS_SETUP.md), polish
