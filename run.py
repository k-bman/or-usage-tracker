#!/usr/bin/env python3
"""Launcher script for the OpenRouter usage monitor.

This script is intentionally dumb: it runs the app with whichever interpreter
invoked it. If PySide6 is missing it fails with an actionable message instead
of quietly switching interpreters.

Use one of these instead, all of which pick the right interpreter for you:

    ortracker                (symlinked into ~/.local/bin by install.sh)
    ./run                    (virtualenv if present, else system Python)
    ./install.sh             (initial setup)
"""

import os
import shutil
import subprocess
import sys

_here = os.path.dirname(os.path.abspath(__file__))


def _notify(message: str) -> None:
    """Show a desktop notification.

    GUI file managers ("Run as a Program" in Nautilus) discard stdout/stderr,
    so fatal errors would otherwise be completely invisible. Only used when
    stderr is not a terminal, so terminal users just read the message.

    Windows GUI launchers may not have a stderr stream at all, so handle
    ``sys.stderr is None`` as well.
    """
    try:
        if sys.stderr is not None and sys.stderr.isatty():
            return
        if sys.platform == "win32":
            import ctypes

            ctypes.windll.user32.MessageBoxW(
                0, message, "OR Usage Tracker", 0x10
            )
            return
        if shutil.which("zenity"):
            subprocess.run(
                [
                    "zenity",
                    "--error",
                    "--no-markup",
                    "--title=OR Usage Tracker",
                    f"--text={message}",
                ],
                check=False,
                timeout=60,
            )
        elif shutil.which("notify-send"):
            subprocess.run(
                ["notify-send", "-u", "critical", "OR Usage Tracker", message],
                check=False,
                timeout=60,
            )
    except Exception:
        # Never let the error reporter itself break the launch.
        pass


try:
    import PySide6  # noqa: F401
    from PySide6 import QtWidgets  # noqa: F401
    import keyring  # noqa: F401
    import requests  # noqa: F401
except ImportError as exc:
    missing = getattr(exc, "name", None) or str(exc)
    if sys.platform == "win32":
        help_text = (
            "Install the dependencies from the project folder:\n"
            "  py -m pip install .\n\n"
            "Then launch the app with:\n"
            "  ortracker"
        )
    else:
        help_text = (
            "Run the app with an interpreter that has it:\n"
            "  ortracker\n"
            "  (or: ./run, which prefers the project virtualenv when it has one)\n\n"
            "If neither has it yet, install the dependencies first:\n"
            "  ./install.sh --venv"
        )
    message = (
        f"A required dependency is missing for {sys.executable}: {missing}.\n\n"
        f"Python interpreter: {sys.executable}\n\n"
        f"{help_text}"
    )
    if sys.stderr is not None:
        print(message, file=sys.stderr)
    _notify(message)
    sys.exit(1)

# Ensure the package directory is in the path
if _here not in sys.path:
    sys.path.insert(0, _here)

from ortracker.gui import run  # noqa: E402

if __name__ == "__main__":
    run()
