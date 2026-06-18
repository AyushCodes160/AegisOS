"""Command-line entry point: `jarvis <command>`.

Phase 1 ships:
    jarvis doctor [--network]   self-diagnosing health check
    jarvis config               print the resolved configuration
    jarvis version              print version + OS

Later phases attach more subcommands to the SAME parser:
    jarvis text "<command>"     run one command through the text pipeline (P2)
    jarvis run                  start the full voice loop (P5)
These are registered now as friendly "not yet" stubs so the surface is stable.
"""
from __future__ import annotations

import argparse
import sys

from . import __version__, platform


def _cmd_doctor(args: argparse.Namespace) -> int:
    from .diagnostics import doctor

    return doctor(network=args.network)


def _cmd_config(_args: argparse.Namespace) -> int:
    from .config import ConfigError, load_config

    try:
        cfg = load_config()
    except ConfigError as exc:
        print(f"Config error:\n{exc}", file=sys.stderr)
        return 1

    # Print without leaking the secret.
    masked = "set" if cfg.anthropic_api_key else "MISSING"
    print(f"source         : {cfg.source_path}{' (example!)' if cfg.used_example else ''}")
    print(f"brain.provider : {cfg.brain.provider}")
    print(f"  claude.model : {cfg.brain.claude.model}")
    print(f"  ollama.model : {cfg.brain.ollama.model}")
    print(f"ANTHROPIC_API_KEY : {masked}")
    print(f"voice.stt      : model={cfg.voice.stt.model} device={cfg.voice.stt.device}")
    print(f"voice.tts      : engine={cfg.voice.tts.engine} voice={cfg.voice.tts.piper_voice}")
    print(f"apps           : {', '.join(sorted(cfg.apps)) or '(none)'}")
    print(f"log level      : {cfg.log_level}")
    return 0


def _cmd_version(_args: argparse.Namespace) -> int:
    print(f"Jarvis {__version__}  ({platform.os_description()}, Python {sys.version.split()[0]})")
    return 0


def _cmd_text(args: argparse.Namespace) -> int:
    """Run one typed command through the full pipeline (brain + skills).

    This is the real thing — your words go to Claude, which picks and runs
    skills. With --hud, drive the on-screen overlay instead of the console."""
    from .bus import ConsolePresenter, build_bus
    from .config import ConfigError, load_config
    from .logging_setup import configure_logging

    command = " ".join(args.command).strip()
    if not command:
        print('Usage: jarvis text "your command"', file=sys.stderr)
        return 2

    try:
        cfg = load_config()
    except ConfigError as exc:
        print(f"Config error:\n{exc}", file=sys.stderr)
        return 1
    configure_logging(cfg.log_level)

    # Surface brain/config problems (e.g. missing API key) before anything else.
    from .brain import BrainError, get_brain

    try:
        get_brain(cfg)
    except BrainError as exc:
        print(f"Can't start the brain:\n{exc}", file=sys.stderr)
        return 1

    if not args.hud:
        bus = build_bus(cfg, presenter=ConsolePresenter())
        resp = bus.handle(command)
        return 0 if resp.ok else 1

    # HUD path: pywebview owns the main thread; run the command on the worker
    # thread it hands us, driving the real overlay with real Claude output.
    from .ui import JarvisOverlay

    overlay = JarvisOverlay()

    def run(hud: JarvisOverlay) -> None:
        hud.set_state("idle")
        bus = build_bus(cfg, presenter=hud)
        bus.handle(command)
        # Leave the window open so you can read the result; close it yourself.

    overlay.start(on_ready=run)
    return 0


def _cmd_hud(args: argparse.Namespace) -> int:
    """Launch the HUD overlay. With --demo, run a scripted state walkthrough so
    you can confirm set_state / say / log_action all reach the HTML."""
    import time

    from .ui import JarvisOverlay

    overlay = JarvisOverlay(debug=args.debug)

    if not args.demo:
        # Just show the HUD idle; user closes it. (Real driving happens from the
        # command loop in later phases.)
        overlay.start(on_ready=lambda hud: hud.set_state("idle"))
        return 0

    def walkthrough(hud: JarvisOverlay) -> None:
        # Runs on a worker thread; safe to sleep + call the hooks here. This
        # mirrors the HUD's own demo, driven entirely from Python through the
        # set_state / say / log_action bridge.
        hud.set_state("idle"); hud.say('Listening for "Hey Jarvis"')
        time.sleep(0.8)
        hud.set_state("listening"); hud.say("open Discord in Chrome and go to general")
        hud.log_user('"open Discord in Chrome and go to general"')
        time.sleep(1.1)
        hud.set_state("thinking"); hud.say("Working it out…")
        hud.log_sys("Parsed → 3 actions", tag="plan")
        time.sleep(1.1)
        hud.set_state("executing"); hud.say("Opening Chrome…")
        hud.log_action("Launch Chrome", tag="run")
        time.sleep(0.9)
        hud.say("Loading Discord…"); hud.log_action("Navigate discord.com", tag="run")
        time.sleep(0.9)
        hud.say("Finding #general…"); hud.log_action("Open #general · my server", tag="run")
        time.sleep(0.9)
        hud.set_state("speaking"); hud.say("Done — you're in #general.", caret=False)
        hud.log_done("You're in #general")
        time.sleep(1.9)
        hud.set_state("idle"); hud.say('Listening for "Hey Jarvis"')

    overlay.start(on_ready=walkthrough)
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    """Start the full voice loop: wake word -> STT -> brain -> skills -> TTS."""
    from .brain import BrainError, get_brain
    from .bus import ConsolePresenter, build_bus
    from .config import ConfigError, load_config
    from .logging_setup import configure_logging

    try:
        cfg = load_config()
    except ConfigError as exc:
        print(f"Config error:\n{exc}", file=sys.stderr)
        return 1
    configure_logging(cfg.log_level)

    try:
        get_brain(cfg)  # surface missing-key / model errors before opening the mic
    except BrainError as exc:
        print(f"Can't start the brain:\n{exc}", file=sys.stderr)
        return 1

    from .voice.loop import VoiceLoop

    if args.hud:
        from .ui import JarvisOverlay

        overlay = JarvisOverlay()

        def boot(hud: JarvisOverlay) -> None:
            bus = build_bus(cfg, presenter=hud)
            VoiceLoop(cfg, bus, hud).run()

        overlay.start(on_ready=boot)
        return 0

    presenter = ConsolePresenter()
    bus = build_bus(cfg, presenter=presenter)
    print("Jarvis is listening. Say \"Hey Jarvis\" — press Ctrl-C to quit.")
    try:
        VoiceLoop(cfg, bus, presenter).run()
    except KeyboardInterrupt:
        print("\nStopped.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="jarvis",
        description="Jarvis — voice-controlled desktop assistant.",
    )
    parser.add_argument("--version", action="store_true", help="print version and exit")
    sub = parser.add_subparsers(dest="command")

    p_doctor = sub.add_parser("doctor", help="self-diagnosing health check")
    p_doctor.add_argument(
        "--network",
        action="store_true",
        help="also test the live Anthropic/Ollama connection",
    )
    p_doctor.set_defaults(func=_cmd_doctor)

    sub.add_parser("config", help="print the resolved configuration").set_defaults(
        func=_cmd_config
    )
    sub.add_parser("version", help="print version + OS").set_defaults(func=_cmd_version)

    p_text = sub.add_parser("text", help="run one typed command (brain + skills)")
    p_text.add_argument("command", nargs="*", help='the command, e.g. "what time is it"')
    p_text.add_argument("--hud", action="store_true", help="drive the on-screen HUD overlay")
    p_text.set_defaults(func=_cmd_text)

    p_run = sub.add_parser("run", help="start the full voice loop (Hey Jarvis)")
    p_run.add_argument("--hud", action="store_true", help="show the on-screen HUD overlay")
    p_run.set_defaults(func=_cmd_run)

    p_hud = sub.add_parser("hud", help="launch the on-screen HUD overlay")
    p_hud.add_argument("--demo", action="store_true", help="run a scripted state walkthrough")
    p_hud.add_argument("--debug", action="store_true", help="open the web inspector")
    p_hud.set_defaults(func=_cmd_hud)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if getattr(args, "version", False):
        return _cmd_version(args)
    if not getattr(args, "command", None):
        parser.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
