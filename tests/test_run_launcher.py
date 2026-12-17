"""Tests for the standalone run.py launcher's cross-platform error handling."""

import sys
from types import SimpleNamespace

import run


class TestLauncherNotification:
    def test_windows_uses_message_box_even_without_stderr(self, monkeypatch):
        calls = []

        def message_box(hwnd, message, caption, flags):
            calls.append((hwnd, message, caption, flags))
            return 1

        fake_user32 = SimpleNamespace(MessageBoxW=message_box)
        fake_ctypes = SimpleNamespace(
            windll=SimpleNamespace(user32=fake_user32))
        monkeypatch.setitem(sys.modules, "ctypes", fake_ctypes)
        monkeypatch.setattr(run.sys, "platform", "win32")
        monkeypatch.setattr(run.sys, "stderr", None)

        run._notify("A required dependency is missing")

        assert calls == [
            (0, "A required dependency is missing", "OR Usage Tracker", 0x10)
        ]

    def test_terminal_skips_notification(self, monkeypatch):
        calls = []
        fake_user32 = SimpleNamespace(
            MessageBoxW=lambda *args: calls.append(args))
        monkeypatch.setitem(
            sys.modules,
            "ctypes",
            SimpleNamespace(windll=SimpleNamespace(user32=fake_user32)),
        )
        monkeypatch.setattr(run.sys, "platform", "win32")
        monkeypatch.setattr(
            run.sys,
            "stderr",
            SimpleNamespace(isatty=lambda: True),
        )

        run._notify("ignored in a terminal")

        assert calls == []
