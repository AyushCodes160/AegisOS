"""On-screen overlay (HUD) for Jarvis.

`overlay.JarvisOverlay` wraps a frameless, always-on-top, transparent pywebview
window that renders an HTML HUD and exposes set_state()/say()/log_action() for
the rest of the app to drive it.
"""
from .overlay import JarvisOverlay  # noqa: F401
