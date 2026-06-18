"""Enables `python -m jarvis ...` as an alternative to the `jarvis` script."""
from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
