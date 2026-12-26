"""Configuration management for the OpenRouter usage monitor."""

import contextlib
import json
import math
import os
import sys
import tempfile
from pathlib import Path
from typing import Mapping, Optional

DEFAULT_FREE_LIMIT = 1000
DEFAULT_REFRESH_INTERVAL_MS = 600000  # 10 minutes
MIN_REFRESH_INTERVAL_MS = 1000
MAX_REFRESH_INTERVAL_MS = 24 * 60 * 60 * 1000
DEFAULT_API_BASE_URL = "https://openrouter.ai/api/v1"
APP_NAME = "ortracker"
ORG_NAME = "or-usage-tracker"
DEFAULT_START_HIDDEN = False


def default_config_dir(
    platform: Optional[str] = None,
    env: Optional[Mapping[str, str]] = None,
) -> Path:
    """Return the per-user configuration directory for this platform.

    Linux/BSD follow the XDG Base Directory spec; Windows uses
    ``%APPDATA%\\ortracker`` (normally ``%USERPROFILE%\\AppData\\Roaming``).
    """
    if platform is None:
        platform = sys.platform
    if env is None:
        env = os.environ

    if platform.startswith("win"):
        base = env.get("APPDATA")
        if not base:
            base = str(Path.home() / "AppData" / "Roaming")
    else:
        base = env.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / APP_NAME


def _coerce_bool(value):
    if isinstance(value, bool):
        return value
    return None


def _coerce_int(value, minimum=None, maximum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    try:
        ivalue = int(value)
    except (ValueError, OverflowError):
        return None
    if minimum is not None:
        ivalue = max(minimum, ivalue)
    if maximum is not None:
        ivalue = min(maximum, ivalue)
    return ivalue


def _coerce_api_base_url(value):
    if not isinstance(value, str) or not value.strip():
        return None
    # Imported lazily to keep config independent of the HTTP client at import
    # time while sharing the exact same URL rules.
    from .api_client import normalize_base_url

    return normalize_base_url(value)


class Config:
    """Manages application configuration persisted as JSON in the user config dir."""

    FREE_LIMIT_KEY = "free_model_daily_limit"
    REFRESH_INTERVAL_KEY = "refresh_interval_ms"
    API_BASE_URL_KEY = "api_base_url"
    DARK_THEME_KEY = "dark_theme"
    USE_24H_KEY = "use_24h_clock"
    START_HIDDEN_KEY = "start_hidden"
    TRACK_FREE_KEY = "track_free_requests"

    _VALIDATORS = {
        FREE_LIMIT_KEY: lambda v: _coerce_int(v, minimum=0),
        REFRESH_INTERVAL_KEY: lambda v: _coerce_int(
            v, minimum=MIN_REFRESH_INTERVAL_MS, maximum=MAX_REFRESH_INTERVAL_MS),
        API_BASE_URL_KEY: _coerce_api_base_url,
        DARK_THEME_KEY: _coerce_bool,
        USE_24H_KEY: _coerce_bool,
        START_HIDDEN_KEY: _coerce_bool,
        TRACK_FREE_KEY: _coerce_bool,
    }

    def __init__(self, path: Optional[Path] = None):
        self._path = Path(path) if path is not None else default_config_dir() / "config.json"
        self._data = self._load_defaults()

    def _load_defaults(self):
        return {
            self.FREE_LIMIT_KEY: DEFAULT_FREE_LIMIT,
            self.REFRESH_INTERVAL_KEY: DEFAULT_REFRESH_INTERVAL_MS,
            self.API_BASE_URL_KEY: DEFAULT_API_BASE_URL,
            self.DARK_THEME_KEY: True,
            self.USE_24H_KEY: False,
            self.START_HIDDEN_KEY: DEFAULT_START_HIDDEN,
            self.TRACK_FREE_KEY: True,
        }

    def load(self):
        """Load configuration from disk, falling back to defaults.

        Values are validated per key: a corrupt or hand-edited file must not
        be able to propagate a wrong type into the refresh timer or the API
        client, where it would raise on every use.
        """
        if not self._path.exists():
            return self
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                stored = json.load(f)
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError, OSError):
            return self
        if not isinstance(stored, dict):
            return self
        for key, coerce in self._VALIDATORS.items():
            if key in stored:
                cleaned = coerce(stored[key])
                if cleaned is not None:
                    self._data[key] = cleaned
        return self

    def save(self):
        """Persist configuration to disk with restrictive permissions.

        Writes to a temp file and renames into place so a symlinked target is
        not followed, then preserves restrictive mode explicitly on POSIX
        because the mode passed to ``os.open`` only applies when creating a new
        file. Windows has no POSIX mode bits; the new file inherits the user's
        profile ACLs.
        """
        self._path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(self._path.parent), prefix=".config-")
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(self._data, f, indent=2)
            if os.name != "nt":
                os.chmod(tmp, 0o600)
            os.replace(tmp, self._path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
            raise

    def _set_validated(self, key: str, value) -> None:
        cleaned = self._VALIDATORS[key](value)
        if cleaned is not None:
            self._data[key] = cleaned

    @property
    def free_model_daily_limit(self) -> int:
        return self._data[self.FREE_LIMIT_KEY]

    @free_model_daily_limit.setter
    def free_model_daily_limit(self, value: int):
        self._set_validated(self.FREE_LIMIT_KEY, value)

    @property
    def refresh_interval_ms(self) -> int:
        return self._data[self.REFRESH_INTERVAL_KEY]

    @refresh_interval_ms.setter
    def refresh_interval_ms(self, value: int):
        self._set_validated(self.REFRESH_INTERVAL_KEY, value)

    @property
    def api_base_url(self) -> str:
        return self._data[self.API_BASE_URL_KEY]

    @api_base_url.setter
    def api_base_url(self, value: str):
        self._set_validated(self.API_BASE_URL_KEY, value)

    @property
    def dark_theme(self) -> bool:
        return self._data[self.DARK_THEME_KEY]

    @dark_theme.setter
    def dark_theme(self, value: bool):
        self._set_validated(self.DARK_THEME_KEY, value)

    @property
    def use_24h_clock(self) -> bool:
        return self._data[self.USE_24H_KEY]

    @use_24h_clock.setter
    def use_24h_clock(self, value: bool):
        self._set_validated(self.USE_24H_KEY, value)

    @property
    def start_hidden(self) -> bool:
        """Whether to launch into the system tray instead of showing the window."""
        return self._data[self.START_HIDDEN_KEY]

    @start_hidden.setter
    def start_hidden(self, value: bool):
        self._set_validated(self.START_HIDDEN_KEY, value)

    @property
    def track_free_requests(self) -> bool:
        """Whether to show free-model quota and free-request counts."""
        return self._data[self.TRACK_FREE_KEY]

    @track_free_requests.setter
    def track_free_requests(self, value: bool):
        self._set_validated(self.TRACK_FREE_KEY, value)


def load_config() -> Config:
    return Config().load()
