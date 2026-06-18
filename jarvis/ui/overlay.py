"""Frameless, always-on-top, transparent HUD overlay backed by pywebview.

The rest of the app drives the HUD through three thread-safe methods that map
onto the JS hooks exposed by jarvis-hud.html:

    set_state(state)               -> window.setState(state)
    say(text, caret=True)          -> window.setLive(text, caret)
    log_action(text, kind, tag)    -> window.log(kind, tag, text)

The HUD's feed rows are styled by `kind` (you | sys | act | ok) and labelled by
`tag` (the little pill). Convenience wrappers (log_user / log_sys / log_done)
cover the common rows so callers don't have to remember the argument order.

Threading model (important):
    pywebview's GUI loop MUST own the main thread (a hard requirement on macOS
    Cocoa). So `start()` blocks on the main thread, and your assistant logic
    runs in the `on_ready` callback, which pywebview invokes on a worker thread
    once the window exists. From there, calling set_state/say/log_action is safe.

Example
-------
    from jarvis.ui import JarvisOverlay

    def run(hud):                     # runs on a worker thread
        hud.set_state("listening")
        hud.say("Opening Discord")
        hud.log_action("open", "Discord")

    JarvisOverlay().start(on_ready=run)   # blocks until the window closes
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Callable

log = logging.getLogger(__name__)

# Valid assistant states (kept in sync with the HUD's setState).
STATES = ("idle", "listening", "thinking", "speaking", "executing")

# Valid feed-row kinds (the HUD styles rows by these — see .row.{kind} in CSS).
LOG_KINDS = ("you", "sys", "act", "ok")

_HUD_DIR = Path(__file__).resolve().parent
_HUD_PRIMARY = _HUD_DIR / "jarvis-hud.html"          # your real HUD

# CSS injected in overlay_mode so only the glass card floats: the desktop shows
# through (the HUD otherwise paints its own simulated-desktop background), and
# the developer "preview controls" panel is hidden.
_OVERLAY_CSS = (
    "html,body{background:transparent!important;}"
    "body::before{display:none!important;}"
    "body{padding:0!important;place-items:center!important;}"
    ".panel{display:none!important;}"
)


class JarvisOverlay:
    """A single HUD window. Create one, then call start() once (it blocks)."""

    def __init__(
        self,
        html_path: str | Path | None = None,
        *,
        title: str = "Jarvis",
        width: int = 470,
        height: int = 600,
        x: int | None = None,
        y: int | None = None,
        overlay_mode: bool = True,
        debug: bool = False,
    ) -> None:
        # overlay_mode floats just the glass card over the desktop and hides the
        # HUD's developer "preview controls". Set False to show the full mockup
        # (useful while iterating on the HTML in a normal window).
        self._html_path = self._resolve_html(html_path)
        self._title = title
        self._size = (width, height)
        self._pos = (x, y)
        self._overlay_mode = overlay_mode
        self._debug = debug
        self._window = None  # set in start()

    # -- setup ------------------------------------------------------------- #
    @staticmethod
    def _resolve_html(html_path: str | Path | None) -> Path:
        p = Path(html_path).expanduser().resolve() if html_path else _HUD_PRIMARY
        if not p.exists():
            raise FileNotFoundError(
                f"HUD HTML not found: {p}. Expected your HUD at {_HUD_PRIMARY}."
            )
        return p

    # -- lifecycle --------------------------------------------------------- #
    def start(self, on_ready: Callable[["JarvisOverlay"], None] | None = None) -> None:
        """Create the overlay window and run the GUI loop. BLOCKS the calling
        (main) thread until the window is closed. `on_ready(self)` runs on a
        worker thread once the window is live — do your assistant work there."""
        try:
            import webview  # pywebview
        except ImportError as exc:  # pragma: no cover - environment-dependent
            raise RuntimeError(
                "pywebview is not installed. Install it with:\n"
                "    pip install pywebview==5.1\n"
                "(macOS pulls pyobjc automatically; Windows needs the WebView2 "
                "runtime, which is preinstalled on current Windows 10/11.)"
            ) from exc

        x, y = self._pos
        # transparent REQUIRES frameless; on_top keeps it above other windows;
        # easy_drag lets the user reposition the borderless panel.
        self._window = webview.create_window(
            self._title,
            url=str(self._html_path),
            width=self._size[0],
            height=self._size[1],
            x=x,
            y=y,
            frameless=True,
            easy_drag=True,
            on_top=True,
            transparent=True,
            # 6-digit hex only; actual see-through comes from transparent=True.
            background_color="#000000",
        )

        def _boot() -> None:
            if self._overlay_mode:
                # Make the body transparent so the desktop shows through and hide
                # the preview panel — leaving just the floating glass card.
                try:
                    self._window.load_css(_OVERLAY_CSS)
                except Exception:
                    log.debug("load_css failed; HUD shown with its own bg", exc_info=True)
            if on_ready is not None:
                try:
                    on_ready(self)
                except Exception:  # never let user code kill the GUI silently
                    log.exception("on_ready callback raised")

        # gui=None lets pywebview auto-pick the platform backend
        # (Cocoa/WebKit on macOS, EdgeChromium/WebView2 on Windows).
        webview.start(_boot, debug=self._debug)

    def close(self) -> None:
        """Destroy the overlay window (ends the GUI loop)."""
        if self._window is not None:
            try:
                self._window.destroy()
            except Exception:  # window may already be gone
                log.debug("overlay close: window already destroyed", exc_info=True)

    # -- the three public hooks -------------------------------------------- #
    def set_state(self, state: str) -> None:
        """Update the assistant state shown on the HUD."""
        if state not in STATES:
            log.warning("unknown state %r; expected one of %s", state, STATES)
        self._call("setState", state)

    def say(self, text: str, caret: bool = True) -> None:
        """Show text as the HUD's live caption (the big line under the reactor).

        `caret` toggles the blinking cursor — leave it on while listening, turn
        it off for a final spoken line if you prefer. This drives the HUD only;
        actual text-to-speech is handled by the voice layer (Phase 5)."""
        self._call("setLive", text, caret)

    def log_action(self, text: str, kind: str = "act", tag: str | None = None) -> None:
        """Append a row to the HUD feed.

        `kind` selects the row style (you | sys | act | ok); `tag` is the little
        pill label (defaults to a sensible per-kind value). A timestamp is added
        by the HUD. Example: log_action("Launch Chrome", kind="act", tag="run")."""
        if kind not in LOG_KINDS:
            log.warning("unknown log kind %r; expected one of %s", kind, LOG_KINDS)
        if tag is None:
            tag = {"you": "you", "sys": "sys", "act": "run", "ok": "done"}.get(kind, kind)
        self._call("log", kind, tag, text)

    # Convenience wrappers for the common feed rows (read better at call sites).
    def log_user(self, text: str) -> None:
        """Log what the user said (styled as a 'you' row)."""
        self.log_action(text, kind="you", tag="you")

    def log_sys(self, text: str, tag: str = "sys") -> None:
        """Log a system/planning note (styled as a 'sys' row)."""
        self.log_action(text, kind="sys", tag=tag)

    def log_done(self, text: str, tag: str = "done") -> None:
        """Log a completed result (styled as an 'ok' row)."""
        self.log_action(text, kind="ok", tag=tag)

    # -- internals --------------------------------------------------------- #
    def _call(self, fn: str, *args) -> None:
        """Invoke a JS hook with JSON-encoded args. Safe to call from any thread;
        no-ops with a warning if the window isn't up yet."""
        if self._window is None:
            log.warning("HUD not started; dropped %s(%s)", fn, args)
            return
        payload = ", ".join(json.dumps(a) for a in args)
        try:
            self._window.evaluate_js(f"window.{fn}({payload})")
        except Exception:
            # A closed window or a HUD missing the hook shouldn't crash callers.
            log.debug("evaluate_js %s failed", fn, exc_info=True)
