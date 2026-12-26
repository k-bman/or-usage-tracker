"""Tests for the standalone run.py launcher's cross-platform error handling."""

import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import run


REPO_DIR = Path(__file__).resolve().parent.parent


def _make_executable(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _shell_env(tmp_path: Path) -> dict:
    env = os.environ.copy()
    env["PATH"] = f"{tmp_path / 'bin'}:{env.get('PATH', os.defpath)}"
    return env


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


@pytest.mark.skipif(
    os.name == "nt" or shutil.which("bash") is None,
    reason="shell launcher integration test requires bash/POSIX",
)
class TestRunShellLauncher:
    def _app_fixture(self, tmp_path: Path):
        app_dir = tmp_path / "app"
        app_dir.mkdir()
        shutil.copy2(REPO_DIR / "run", app_dir / "run")
        (app_dir / "run.py").write_text(
            "import sys\n"
            "print('RUNPY:' + '|'.join(sys.argv[1:]))\n"
        )
        return app_dir

    def test_symlink_invocation_resolves_real_script_dir(self, tmp_path):
        app_dir = self._app_fixture(tmp_path)
        _make_executable(
            app_dir / ".venv" / "bin" / "python",
            "#!/usr/bin/env bash\n"
            "if [ \"$1\" = \"-c\" ]; then\n"
            "  case \"$2\" in\n"
            "    *PySide6.QtWidgets*keyring*requests*) exit 0 ;;\n"
            "    *) exit 1 ;;\n"
            "  esac\n"
            "fi\n"
            f"exec {sys.executable} \"$@\"\n",
        )
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        launcher = bin_dir / "ortracker"
        launcher.symlink_to(app_dir / "run")

        result = subprocess.run(
            [str(launcher), "hello", "world"],
            capture_output=True,
            text=True,
            env=_shell_env(tmp_path),
            check=False,
        )
        assert result.returncode == 0, result.stderr
        assert "RUNPY:hello|world" in result.stdout

    def test_partial_venv_falls_back_to_system_interpreter(self, tmp_path):
        app_dir = self._app_fixture(tmp_path)
        _make_executable(
            app_dir / ".venv" / "bin" / "python",
            "#!/usr/bin/env bash\n"
            "exit 1\n",
        )
        _make_executable(
            tmp_path / "bin" / "python3",
            "#!/usr/bin/env bash\n"
            "if [ \"$1\" = \"-c\" ]; then\n"
            "  case \"$2\" in\n"
            "    *PySide6.QtWidgets*keyring*requests*) exit 0 ;;\n"
            "    *) exit 1 ;;\n"
            "  esac\n"
            "fi\n"
            "echo \"SYSTEM:$1\"\n",
        )
        launcher = tmp_path / "bin" / "ortracker"
        launcher.symlink_to(app_dir / "run")

        result = subprocess.run(
            [str(launcher)],
            capture_output=True,
            text=True,
            env=_shell_env(tmp_path),
            check=False,
        )
        assert result.returncode == 0, result.stderr
        assert result.stdout.startswith("SYSTEM:")
        assert result.stdout.strip().endswith("run.py")

    def test_uninstall_symlink_resolves_real_script_dir(self, tmp_path):
        app_dir = tmp_path / "app"
        app_dir.mkdir()
        shutil.copy2(REPO_DIR / "uninstall.sh", app_dir / "uninstall.sh")
        (app_dir / ".venv").mkdir()
        (app_dir / "or_usage_tracker.egg-info").mkdir()

        home = tmp_path / "home"
        config_dir = home / ".config" / "ortracker"
        config_dir.mkdir(parents=True)
        (config_dir / "config.json").write_text("{}")
        (config_dir / "window.ini").write_text("[window]\ngeometry=\n")
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        launcher = bin_dir / "uninstall.sh"
        launcher.symlink_to(app_dir / "uninstall.sh")

        env = _shell_env(tmp_path)
        env["HOME"] = str(home)
        env.pop("XDG_CONFIG_HOME", None)
        env.pop("XDG_DATA_HOME", None)
        result = subprocess.run(
            [str(launcher), "--purge"],
            input="n\n",
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        assert not (app_dir / ".venv").exists()
        assert not (app_dir / "or_usage_tracker.egg-info").exists()
        assert not config_dir.exists()

    def test_install_symlink_resolves_real_script_dir(self, tmp_path):
        app_dir = tmp_path / "app"
        app_dir.mkdir()
        shutil.copy2(REPO_DIR / "install.sh", app_dir / "install.sh")
        shutil.copytree(
            REPO_DIR / "ortracker" / "assets",
            app_dir / "ortracker" / "assets",
        )
        (app_dir / "run").write_text("#!/usr/bin/env bash\n")

        _make_executable(
            tmp_path / "bin" / "python3",
            "#!/usr/bin/env bash\n"
            "if [ \"$1\" = \"--version\" ]; then echo 'Python 3.12.0'; exit 0; fi\n"
            "if [ \"$1\" = \"-c\" ]; then\n"
            "  case \"$2\" in\n"
            "    *qVersion*) echo '6.8.0' ;;\n"
            "    *get_keyring*) echo 'keyring.backends.SecretService.Keyring' ;;\n"
            "    *libqwayland*) exit 1 ;;\n"
            "    *) exit 0 ;;\n"
            "  esac\n"
            "  exit 0\n"
            "fi\n"
            "exit 0\n",
        )
        installer = tmp_path / "bin" / "installer"
        installer.symlink_to(app_dir / "install.sh")

        home = tmp_path / "home"
        home.mkdir()
        env = _shell_env(tmp_path)
        env["HOME"] = str(home)
        env["XDG_CONFIG_HOME"] = str(home / ".config")
        env["XDG_DATA_HOME"] = str(home / ".local" / "share")

        result = subprocess.run(
            [str(installer), "--native"],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        launcher = home / ".local" / "bin" / "ortracker"
        assert launcher.is_symlink()
        assert os.readlink(launcher) == str(app_dir / "run")
        desktop = (
            home / ".local" / "share" / "applications"
            / "or-usage-tracker.desktop"
        )
        assert desktop.is_file()
        assert str(app_dir / "run") in desktop.read_text()
        icon = (
            home / ".local" / "share" / "icons" / "hicolor"
            / "scalable" / "apps" / "or-usage-tracker.svg"
        )
        assert icon.is_file()
