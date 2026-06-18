"""Centralized logging setup.

One call to `configure_logging()` from the CLI wires up a readable console
handler (via Rich) and a rotating file handler under logs/. Every module just
does `logging.getLogger(__name__)` and inherits this.
"""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from . import paths


def configure_logging(level: str = "INFO") -> None:
    """Idempotent: safe to call more than once (won't stack handlers)."""
    root = logging.getLogger()
    if getattr(root, "_jarvis_configured", False):
        root.setLevel(level)
        return

    root.setLevel(level)

    # --- Console: prefer Rich for color/alignment, fall back to plain stderr ---
    try:
        from rich.logging import RichHandler

        console: logging.Handler = RichHandler(
            rich_tracebacks=True, show_path=False, markup=False
        )
        console.setFormatter(logging.Formatter("%(message)s", datefmt="[%X]"))
    except Exception:  # pragma: no cover - rich should be installed
        console = logging.StreamHandler()
        console.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")
        )
    console.setLevel(level)
    root.addHandler(console)

    # --- File: rotating, full detail, never crashes startup if unwritable ---
    try:
        paths.ensure_runtime_dirs()
        file_handler = RotatingFileHandler(
            paths.LOGS_DIR / "jarvis.log",
            maxBytes=1_000_000,
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(
            logging.Formatter(
                "%(asctime)s %(levelname)-7s %(name)s [%(filename)s:%(lineno)d]: %(message)s"
            )
        )
        root.addHandler(file_handler)
    except OSError as exc:  # disk full / permissions — log to console and move on
        root.warning("File logging disabled (%s); continuing with console only.", exc)

    root._jarvis_configured = True  # type: ignore[attr-defined]
