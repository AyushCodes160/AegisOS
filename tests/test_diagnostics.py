"""Tests for the doctor checks and OS detection.

These deliberately avoid the heavy voice deps: they assert on structure and the
core probes, which must work on any machine.
"""
from __future__ import annotations

from jarvis import platform
from jarvis.diagnostics import FAIL, PASS, WARN, Check, _check_python, run_checks


def test_os_detection_consistent():
    os_name = platform.current_os()
    assert os_name in ("macos", "windows", "linux", "unknown")
    # Exactly one of the helpers can be true for a real OS.
    assert sum([platform.is_macos(), platform.is_windows()]) <= 1


def test_os_description_nonempty():
    assert platform.os_description()


def test_python_check_passes_on_supported():
    # We run the test suite on a supported interpreter, so this is PASS or WARN
    # (WARN only if you're on 3.13+), never FAIL.
    assert _check_python().status in (PASS, WARN)


def test_run_checks_returns_checks_without_network():
    checks = run_checks(network=False)
    assert checks, "expected at least some checks"
    assert all(isinstance(c, Check) for c in checks)
    assert all(c.status in (PASS, WARN, FAIL) for c in checks)
    names = {c.name for c in checks}
    assert "Python version" in names
    assert "Operating system" in names


def test_no_network_check_present_by_default():
    checks = run_checks(network=False)
    assert any(c.name == "Network checks" for c in checks)
