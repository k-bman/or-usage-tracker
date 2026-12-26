# OR Usage Tracker

A lightweight desktop application for Linux and Windows 10/11 that tracks your OpenRouter API usage and free request limits.

Unofficial. Not affiliated with or endorsed by OpenRouter.

## Quick start

### Linux

```bash
git clone https://github.com/k-bman/or-usage-tracker.git
cd or-usage-tracker
./install.sh
```

The installer picks one of two modes automatically:

- **native** — uses your distribution's PySide6 / keyring / requests packages
  with the system Python. Nothing is downloaded and no virtualenv is created.
  If the system Python cannot import the dependencies, the installer falls
  back to:
- **venv** — creates `./.venv` and installs the dependencies from PyPI
  (~300 MB, mostly the bundled Qt in the PySide6 wheel).

Either way it adds an "OR Usage Tracker" entry to your application menu,
installs its icon, and links an `ortracker` command into `~/.local/bin`. Force
one with `./install.sh --native` or `./install.sh --venv`.

Then launch it — from the application menu, or:

```bash
ortracker
```

To remove it later: `./uninstall.sh` (add `--purge` to also delete the
virtualenv, the config and, when you confirm the prompt, the stored API key).

### Windows

From PowerShell (requires Git for Windows):

```powershell
git clone https://github.com/k-bman/or-usage-tracker.git
cd or-usage-tracker
py -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -e .
.\.venv\Scripts\ortracker.exe
```

This creates a project virtualenv and launches the app without a console
window. See [Windows installation](#windows) for details and the optional
standalone build, and [Windows uninstallation](#windows-uninstallation) to
remove it later.

After launching on either platform, open **Settings** (Ctrl+,) and paste your
OpenRouter API key. Nothing else to configure; the key goes to your system
credential store (GNOME Keyring / KWallet on Linux, Windows Credential
Manager on Windows) and is never written to the app's config file or logs.

## Features

- **Free-model quota tracking**: See how many of your daily free-model requests are used / remaining / limit — or turn it off if you only use paid models
- **Daily usage summary**: Spending for the current period, resets at midnight UTC
- **Quota icon**: A quota-ring app icon for the titlebar/task switcher, plus a tray icon colored by free quota state (green/amber/red when free tracking is on) with the numbers in its tooltip
- **Close to tray**: Closing the window hides it and keeps background refresh running; quit from the tray menu (or Ctrl+Q while the window is focused)
- **Start hidden in tray**: Optional — launch straight into the tray instead of opening the window
- **Automatic refresh**: Configurable background refresh interval (default: 10 minutes)
- **Dark theme support**: Custom dark color palette
- **24-hour clock toggle**: Switch between 12h and 24h time formats
- **Keyboard shortcuts**: Ctrl+R to refresh, Ctrl+, for settings, Ctrl+Q to quit
- **Secure credential storage**: Uses the `keyring` library with native system keyring backends
- **Error resilience**: Shows last-known data from the current session when offline, clear error states
- **Cross-desktop**: Works on GNOME, KDE Plasma, Cinnamon, Hyprland/Sway, other Linux desktops (Wayland and X11), and Windows 10/11

## Requirements

- Linux (GNOME, KDE Plasma, Cinnamon, Hyprland/Sway, or other desktops) or Windows 10/11
- Python 3.10+
- A working credential store: GNOME Keyring / KWallet on Linux, Windows Credential Manager on Windows
- On Linux: Qt's native libraries — already present on any desktop system; only a bare
  server or container needs them installed explicitly (see below). On Windows the PySide6 wheel bundles everything it needs.

Python dependencies (**PySide6**, `keyring`, `requests`) come either from your
distribution's packages (native mode) or from a project virtualenv (venv
mode), so nothing is ever installed into your system Python.

## Installation

### Windows

Windows 10/11 with Python 3.10+ installed (including the `py` launcher) and
PowerShell. From the project directory:

```powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -e .
.\.venv\Scripts\ortracker.exe
```

`ortracker` is installed as a GUI script, so on Windows it launches without a
console window. The API key is stored in Windows Credential Manager and
settings are saved to `%APPDATA%\ortracker\config.json`. The custom ring icon
is embedded in the package, including the multi-size `.ico` used by Windows
taskbar and shortcut integration.

To build a standalone windowed executable (optional, requires PyInstaller):

```powershell
.\.venv\Scripts\python -m pip install pyinstaller
.\.venv\Scripts\pyinstaller --windowed --name OR-Usage-Tracker `
  --icon ortracker\assets\icons\or-usage-tracker.ico `
  --collect-data ortracker run.py
```

The result is under `dist\OR-Usage-Tracker\`. The Linux installer and desktop
entry (`install.sh`, `uninstall.sh`, and `or-usage-tracker.desktop`) are not
used on Windows.

### Linux system packages

Qt's native libraries are needed either way — pip can supply the Python
bindings but *not* these. On a desktop system they are already present; on a
minimal server or container, install them first:

```bash
# Arch
sudo pacman -S --needed libglvnd libxkbcommon fontconfig
# Fedora
sudo dnf install mesa-libGL libxkbcommon fontconfig
# Ubuntu/Debian
sudo apt install libegl1 libgl1 libxkbcommon0 libfontconfig1
```

For native mode you also need the Python packages themselves:

```bash
# Arch
sudo pacman -S --needed pyside6 python-keyring python-requests
# Fedora
sudo dnf install python3-pyside6 python3-keyring python3-requests
# Ubuntu/Debian
sudo apt install python3-pyside6.qtwidgets python3-keyring python3-requests
```

The installer probes for all three; if any are missing it falls back to venv
mode on its own. For native Wayland
rendering rather than XWayland, install the Qt Wayland plugin too
(`qt6-wayland`); the installer warns if it is missing.

### Linux install

```bash
git clone https://github.com/k-bman/or-usage-tracker.git
cd or-usage-tracker
./install.sh
```

The installer picks a mode by probing the system Python (see
[Two installation modes](#two-installation-modes)), verifies PySide6 / the
Wayland plugin / your keyring backend, installs a desktop entry under
`${XDG_DATA_HOME:-~/.local/share}/applications/` plus the icon under
`${XDG_DATA_HOME:-~/.local/share}/icons/hicolor/`, and links `ortracker` into
`~/.local/bin`. It does not install the test extras and does not run the test
suite.

Nothing is ever installed into your system Python, and
`./uninstall.sh --purge` removes everything it added: the desktop entry, the
installed icon, the `~/.local/bin` launcher, `./.venv` (if there is one), the
editable-install metadata, `${XDG_CONFIG_HOME:-~/.config}/ortracker`, and — if
you confirm the prompt — the API key in your keyring. Without `--purge` it
removes the desktop entry, icon and launcher, and leaves the rest in place.

### Two installation modes

| | native | venv |
|---|---|---|
| Interpreter | system Python | `./.venv` |
| PySide6 from | your distro's package | PyPI |
| Disk | ~9 MB (Qt usually already installed) | ~300 MB |
| After an OS upgrade | keeps working | must re-run `./install.sh --venv` |
| Qt version | whatever the distro ships | whatever PyPI ships |
| Needs `--break-system-packages` | never | never |

**native** is the default when the system Python can import PySide6, keyring
and requests. Nothing is downloaded, no virtualenv is created, and because
Arch's `pyside6` binds to the Qt you already have, the marginal cost is a 9 MB
package rather than the 300 MB the PyPI wheel needs (it bundles its own copy of
Qt).

**venv** is the fallback, and the right choice when your distribution has no
PySide6 bindings, or when you need a newer PySide6 than it ships.

Force either with `./install.sh --native` or `./install.sh --venv`. Forcing
`--native` fails loudly rather than quietly doing something else.

A **management key** is recommended, and when you create it you can set it to
**read-only** — a read-only key can't make any changes to your account. A
regular API key also works fine; the app then falls back to `/key` for
information about that key.

## Arch / Hyprland (Omarchy)

The app is a Qt6 (PySide6) application and runs natively on Wayland, so it works on Hyprland as-is. A few notes specific to Arch + Hyprland:
Arch's `extra` repository now ships them as **`pyside6`** (it `Provides: qt6-python-bindings`
and installs `usr/lib/python3.x/site-packages/PySide6/`):

```bash
pacman -Si pyside6 | grep -E 'Description|Provides'
sudo pacman -S --needed pyside6 python-keyring python-requests
./install.sh          # detects native mode automatically
```

So on Arch the default is native mode: ~9 MB of bindings against the Qt you
already have, versus ~300 MB for the PyPI wheel with its bundled Qt.

The venv mode is still there for when you want a newer PySide6 than Arch ships,
or if Arch is mid-rebuild after a Python upgrade and the bindings are briefly
unavailable. Its PySide6 wheels are `abi3` builds (`cp310-abi3`), so one wheel
works across Python 3.10–3.15.

One thing to know about a project-local `.venv`: it is not self-contained. It
symlinks to `/usr/bin/python3`, and `pyvenv.cfg` records `home = /usr/bin`, so
when Arch upgrades Python and removes the old interpreter, the venv's `bin/python`
becomes a dangling symlink and the app stops working until you re-run
`./install.sh --venv`. Native mode has no such coupling — the app is pure Python
and keeps running across OS upgrades.

### Why PySide6-Essentials

The app imports only `QtCore`, `QtGui` and `QtWidgets`, all of which ship in
the smaller **PySide6-Essentials** package. The full `PySide6` metapackage also
pulls QtWebEngine, Qt3D and QtQuick, none of which are used here:

| Package | Installed size |
|---------|----------------|
| `PySide6` (full) | 672 MB |
| `PySide6-Essentials` | **245 MB** |

The import name is identical (`PySide6`), so nothing in the code changes.

### Credentials on Hyprland

The app stores the API key through `keyring`, which needs a running credential
daemon:

- **Hyprland / Omarchy / GNOME-style**: `gnome-keyring-daemon --components=secrets`.
  Login is configured via `pam_gnome_keyring.so auto_start`, so the default
  keyring is unlocked at login and no password prompt appears.
- **KDE Plasma**: KWallet.

`install.sh` prints the detected keyring backend and warns if keyring reports a `keyring.backends.fail` backend (no usable credential store). On Arch that backend comes from the `python-keyring` and `python-secretstorage` packages.

If a key lookup ever hangs, your keyring is probably locked — log out and back in rather than reinstalling.

### Wayland notes

- Qt6 loads the Wayland platform plugin automatically. Confirm with
  `hyprctl clients | grep -i ortracker` after launching.
- If the app misbehaves under a specific compositor version, force XWayland for
  one run: `QT_QPA_PLATFORM=xcb ./run`.
- For plugin debugging: `QT_DEBUG_PLUGINS=1 ./run`.
- No `xdg-desktop-portal` is required — the app uses only Qt's built-in
  widgets and dialogs.

### System tray

On Windows the app uses the native notification area automatically. On Linux
the tray icon is a `StatusNotifierItem` (the protocol GTK/Qt apps use on
Wayland), which means **something on the bus has to host tray icons**. Your
Omarchy bar does exactly that — quickshell owns both
`org.kde.StatusNotifierWatcher` and a `org.kde.StatusNotifierHost-*`, and the
`omarchy.tray` bar widget draws the icons:

```bash
# Is an item registered for this app?
busctl --user get-property org.kde.StatusNotifierWatcher /StatusNotifierWatcher \
  org.kde.StatusNotifierWatcher RegisteredStatusNotifierItems
```

On KDE Plasma the panel provides the host. On a bare sway/wlroots setup with
no tray host, the app detects this (`QSystemTrayIcon.isSystemTrayAvailable()`),
skips the icon, and behaves like a normal window: closing quits instead of
hiding. The same fallback runs if the host disappears while the app is
running — a 15 s liveness check restores normal closing and re-shows the
window, so the app can never end up hidden with no way to reach it.

Tray behavior:

- Left-click (or double-click) the icon to show and focus the window.
- The icon color mirrors the progress bar thresholds: green below 80%, amber
  at 80%+, red at 90%+, grey with no key configured or while loading, red on
  error. When **Track free model requests** is disabled, the icon stays green
  instead of reflecting the quota.
- The tooltip carries the numbers (e.g. `750 free requests remaining
  (250 / 1,000) — $1.23 today — $99.00 credits remaining`).
  When **Track free model requests** is disabled, only spending (when non-zero),
  BYOK spending (when non-zero), and credits (when reported) are shown.
- Menu: **Show Dashboard**, **Refresh Now**, **Settings…**, **Quit**.

### Optional Hyprland integration

These are copy-paste snippets; the installer does not modify your Hyprland
configuration.

Start the app with your session (`~/.config/hypr/autostart.lua`):

```lua
o.launch_on_start("or-usage-tracker")
```

Open it as a small floating panel instead of letting Hyprland tile it
(`~/.config/hypr/looknfeel.lua` or `~/.config/hypr/hyprland.lua` — your
`looknfeel.lua` is loaded after Omarchy's defaults, so it wins):

```lua
-- OR Usage Tracker: float as a panel, never tiled
o.window("or-usage-tracker", {
  float = true,
  no_shadow = true,
  no_dim = true,
  no_blur = true,
})
```

Notes on this rule:

- The class `or-usage-tracker` comes from `QGuiApplication.setDesktopFileName()`
  in `ortracker/gui.py`. Without it the window class is the interpreter name
  (`python3`), and a class rule would float every Python app on your system.
- Hyprland centers new floating windows automatically, so no `center` effect is
  needed. The app's own `move()` call only has an effect under XWayland.
- `no_gaps` is not a Hyprland effect — gaps are global/workspace settings, so
  `no_dim`/`no_blur`/`no_shadow` are used to get a flat, gap-free-looking panel.
- The window opens at its natural 420×260 size. Add `persistent_size = true` to
  make Hyprland remember a size you resize it to, or `min_size`/`max_size` to
  clamp resizing.
- The Settings dialog uses the same app id, so this rule floats it as well.

After editing, reload Hyprland with `hyprctl reload` (or restart the session).
Check the result with:

```bash
hyprctl clients -j | jq '.[] | select(.class == "or-usage-tracker") | {class, floating, size}'
```

### Why Python/Qt rather than another language

Wayland support on Hyprland depends on the **toolkit**, not the language. Qt6
is the most predictable choice for plain Wayland compositors, and PySide6's
`abi3` wheel keeps the Python version independent. A rewrite in C++/Rust/Go
would not improve Hyprland compatibility — it would only change how the app is
packaged — while discarding a working UI and its test suite.

If you later want the app **inside the Omarchy bar**, that is a frontend swap
rather than a language swap: keep `ortracker/` as the backend, expose a JSON
mode, and render it with a small QML frontend (your bar is
[quickshell](https://quickshell.outfoxxed.me/), which is QtQuick-based).

## Usage

### Launching

Pick whichever fits:

| Command | When to use |
|---------|-------------|
| `ortracker` | Linux, anywhere after `./install.sh` (symlinked into `~/.local/bin`) |
| `.\.venv\Scripts\ortracker.exe` | Windows venv install (no console window) |
| App menu | Linux, "OR Usage Tracker" from your desktop launcher |
| `./run` | Linux, from the project directory, or "Run as a Program" in a file manager |
| `./launch` | Linux, from the project directory; creates/reuses `./.venv` automatically if dependencies are missing |
| `./.venv/bin/python run.py` | Linux venv mode only, if you prefer to be explicit |

The `ortracker` command, app-menu entry and `./run` all go through `./run`,
which prefers the project virtualenv when it can import PySide6 and otherwise
uses the system interpreter. The Windows executable, `./launch`, and the
explicit `./.venv/bin/python run.py` command invoke `run.py` directly with the
selected interpreter.

`run.py` is a plain launcher: it uses whichever interpreter invoked it and
fails with an actionable message if that interpreter is missing `PySide6`,
`keyring` or `requests`. On Linux it also shows the error as a dialog or
desktop notification (via `zenity` or `notify-send`), and on Windows as a
native message box, since GUI launchers discard stderr. Use `ortracker` or
`./run` on Linux, or `.\.venv\Scripts\ortracker.exe` on Windows, so the right
interpreter is picked up automatically.

### First-time setup: Configuring credentials

1. Go to https://openrouter.ai/settings/management-keys
2. Create a **Management API Key** (read-only is recommended)
   - Optionally set an expiration date on the key for security.
3. Copy the key
4. In the app, open **Settings** (settings button in the header or Ctrl+,)
5. Paste the key into the "API Key" field
6. Click **Save Key**, then **Test Connection** to verify

The key is stored using the `keyring` library, which automatically selects the
appropriate native credential store for your desktop:

- GNOME Keyring (GNOME, Cinnamon)
- KWallet (KDE Plasma)
- Windows Credential Manager (Windows)

The app never writes the key to its config file or application logs.

To change the key later: open Settings, enter the new key, and click **Save Key**.

### Settings

Configurable options (in Settings):

| Setting | Default | Description |
|---------|---------|-------------|
| API Key | (none) | Your OpenRouter API key |
| Refresh interval | 10 minutes | How often to auto-refresh usage data |
| Track free model requests | On | Show the free-model quota bar and request count; when off, show only spending, credits, and the updated time |
| Dark theme | On | Enable dark color scheme |
| 24-hour clock | Off | Use 24-hour time format for "Last Updated" |
| Start hidden in tray | Off | Start in the system tray instead of opening the window (ignored when no tray is available) |

Settings are saved automatically when you click **Apply**, and persist between sessions via a config file at `~/.config/ortracker/config.json` on Linux (or `$XDG_CONFIG_HOME/ortracker/config.json` when set) or `%APPDATA%\ortracker\config.json` on Windows.

### Display

The main window shows:

- **Free Model Requests**: A progress bar with remaining count and used/total ratio (e.g., "750 remaining", "(250 / 1,000)"). Hidden when **Track free model requests** is disabled, and the window shrinks to fit the remaining stats.
- **Spending Today**: USD cost of today's usage
- **Credits remaining**: lifetime credits minus lifetime usage, when available
- **Updated**: Time of last successful fetch (12-hour by default; 24-hour when enabled)

The progress bar color indicates quota usage level:

- **Green**: Normal (below 80%)
- **Amber**: Warning (80%+)
- **Red**: Critical (90%+)

When a system tray is available, closing the window hides it instead of
quitting; the app keeps refreshing and can be reopened from the tray icon.
Quit from the tray menu (or with Ctrl+Q while the window is focused). Without a
tray, closing quits as usual.

### Network behavior

- When the network is unavailable, the app keeps displaying the last-known data from the current session with an error indicator.
- Authentication errors prompt you to check your credentials.
- Rate limit errors are displayed with guidance.

## Architecture

```
or-usage-tracker/
├── ortracker/
│   ├── __init__.py          # Package marker
│   ├── __main__.py          # Module entry point (python -m ortracker)
│   ├── assets/icons/        # App icon (SVG and multi-size Windows ICO)
│   ├── config.py            # Configuration (JSON in user config dir; %APPDATA% on Windows)
│   ├── credentials.py       # Secure credential storage via keyring library
│   ├── api_client.py        # OpenRouter REST API client
│   ├── usage.py             # Data parsing, aggregation, quota calculations
│   ├── models.py            # Data classes (UsageSummary, DailyUsage, etc.)
│   ├── app_state.py         # State manager with background refresh (thread-safe)
│   └── gui.py               # PySide6/Qt6 UI (MainWindow, SettingsDialog, QuotaApplication)
│       ├── MainThreadDispatcher    # Thread-safe callback dispatch to Qt main thread
│       ├── TrayIcon                # QSystemTrayIcon (StatusNotifierItem) with menu
│       └── QuotaApplication        # QApplication subclass (owns tray, window, quit)
├── tests/
│   ├── __init__.py
│   ├── conftest.py          # Forces the headless Qt platform for every run
│   ├── test_usage.py        # Usage calculation tests
│   ├── test_api_client.py   # API client tests
│   ├── test_state_config.py # Config, state and credential tests
│   ├── test_gui.py          # PySide6 GUI and system tray tests (pytest-qt)
│   └── test_run_launcher.py # Launcher error handling tests
├── run.py                   # Standalone launcher (uses the invoking interpreter)
├── run                      # Linux launcher: prefers ./.venv, else the system Python
├── launch                   # One-command local launcher (creates .venv if needed)
├── install.sh               # Installer (native or venv mode; desktop entry, launcher)
├── uninstall.sh             # Uninstaller script (--purge for a full removal)
└── or-usage-tracker.desktop # Desktop entry file
```

### Data flow

1. `app_state.py` calls the API client on a timer (background thread)
2. `api_client.py` calls OpenRouter endpoints with the API key:
   - `GET /api/v1/keys` — lists API keys with `free_model_daily_requests` (Management key only)
   - `GET /api/v1/key` — current key info (works with any valid API key; fallback)
   - `GET /api/v1/activity?date=<utc_today>` — per-model activity for today
   - `GET /api/v1/credits` — account credit balance
3. `usage.py` parses the responses and computes:
   - Free model quota (limit, used, remaining) from key data
   - Total requests/tokens/spending from activity data
4. Results stored in `UsageSummary` (see `models.py`)
5. `gui.py` observes state changes and updates the display

### API reference

The application uses these OpenRouter endpoints:

| Endpoint | Purpose | Auth Required |
|----------|---------|----------------|
| `GET /api/v1/keys` | Lists all API keys with `free_model_daily_requests.{limit, remaining, used}` | Management key |
| `GET /api/v1/key` | Current key info (fallback for regular API keys) | Any valid key |
| `GET /api/v1/activity?date=<date>` | Per-model activity for a UTC date (requests, tokens, cost) | Management key |
| `GET /api/v1/credits` | Account credit balance (total purchased, total used) | Any API key (organization accounts: management key or org-admin/owner-created personal key) |

Free-model requests are identified by the `:free` suffix in model slugs (e.g., `openai/gpt-4o:free`), as documented in OpenRouter's [Free Variant guide](https://openrouter.ai/docs/guides/routing/model-variants/free).

If `/keys` fails with a permission or authentication error (for example with a
regular API key), the app falls back to `/key`. Other `/activity` API errors are
treated as empty activity, while network and rate-limit errors abort the refresh
and surface the error (keeping last-known data when available). `/credits`
failures are ignored.

## Running tests

```bash
# The installer brings in the runtime dependencies only, and in native mode
# there is no virtualenv at all. Contributors want the venv:
./install.sh --venv
./.venv/bin/python -m pip install -e ".[dev]"

./.venv/bin/python -m pytest tests/ -q
```

On Windows:

```powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\python -m pytest tests/ -q
```

The tests always run headless: `tests/conftest.py` forces
`QT_QPA_PLATFORM=offscreen` before Qt loads, so the GUI tests never open windows
on your real desktop session (a desktop environment may export
`QT_QPA_PLATFORM=wayland;xcb`, which would otherwise make every widget a real
compositor window). Set `ORTRACKER_TEST_PLATFORM=wayland` to override that for
a single debugging run.

`install.sh` does not run the suite — its dependency checks are the
install-time verification, and the tests belong to development and CI.

### Continuous integration

`.github/workflows/tests.yml` runs the suite on Linux for Python 3.10–3.14 and
on Windows for Python 3.10 and 3.14 on pushes to `main`, pull requests, and
manual runs, plus a history-wide secret scan with
[gitleaks](https://github.com/gitleaks/gitleaks).

### Secret scanning locally

Two `pre-commit` hooks run locally: one blocks commits containing hardcoded
secrets (API keys, private keys, tokens), the other lints the shell scripts
with shellcheck.

```bash
sudo pacman -S gitleaks shellcheck pre-commit
# or, if gitleaks and shellcheck are already on PATH: pip install pre-commit
pre-commit install
```

The hook runs `gitleaks` from `PATH` (`repo: local` + `language: system` in
`.pre-commit-config.yaml`, so nothing is downloaded). It scans **staged
content only** and can be skipped with `git commit --no-verify` — the CI
secret scan on pushes to `main` and pull requests covers that gap, and the
case of a key landing in history.

The single deliberate exception lives in `.gitleaks.toml`: the fake
`sk-or-v1-TOPSECRET` fixture used by the error-redaction tests. It is
allowlisted by exact literal, never by prefix, so real OpenRouter keys are
still detected.

Tests cover:
- Parsing OpenRouter API responses (keys, activity, credits)
- Distinguishing free vs. paid models (`:free` suffix detection)
- Daily usage aggregation from per-model activity data
- Quota calculation and warning thresholds (80%, 90%, 100%+)
- Handling empty, malformed, and missing-field responses
- Timezone/date-boundary edge cases (UTC conversion)
- Rate limit header parsing
- API client error handling (401, 403, 429, network errors)
- PySide6 GUI rendering and state transitions (via pytest-qt)
- System tray icon: color per quota level, rendered pixmap pixels, menu contents and callbacks, close-to-tray vs. close-to-quit, launch visibility rules
- Launcher error notification (`run.py`'s `_notify` helper)

Tests use mocked API responses — no real OpenRouter account or key is needed.

## Uninstallation

### Linux

```bash
./uninstall.sh          # desktop entry, icon + ~/.local/bin launcher only
./uninstall.sh --purge  # everything the installer added
```

`--purge` additionally removes `./.venv` (if there is one), the
`or_usage_tracker.egg-info` metadata and
`${XDG_CONFIG_HOME:-~/.config}/ortracker`, and asks before deleting your stored
API key from the system keyring. Either way the script prints a summary of what
it removed and what it deliberately left alone.

In native mode nothing was pip-installed, so there is nothing to uninstall from
your system Python; `--purge` prints example package removal commands for Arch,
Fedora and Ubuntu (never executed) instead, since those packages are likely
shared with your other applications.

The application directory itself is never deleted by the script. To remove the
source as well:
```bash
rm -rf /path/to/or-usage-tracker
```

If you ever remove the keyring entry by hand instead, use whichever interpreter
has the `keyring` module:
```bash
# venv mode
./.venv/bin/python -c "import keyring; keyring.delete_password('ortracker', 'default')"
# native mode
python3 -c "import keyring; keyring.delete_password('ortracker', 'default')"
```

### Windows uninstallation

From PowerShell in the project directory, remove the stored API key (optional),
then the virtualenv and configuration:

```powershell
.\.venv\Scripts\python -c "import keyring; keyring.delete_password('ortracker', 'default')"
Remove-Item -Recurse -Force .venv
Remove-Item -Recurse -Force "$env:APPDATA\ortracker"
```

If the virtualenv is already gone, remove the `ortracker` (or
`default@ortracker`) entry from **Windows Credential Manager** instead. If you
built the optional standalone executable, delete `dist\OR-Usage-Tracker` as
well. Then delete the source directory if you no longer want it.

## Security notes

- API keys are stored via the **keyring library**, which uses the system's native
  credential store — they are encrypted at rest by the store and never written
  to the app's config files or application logs.
- Error messages never include the API key value (it is redacted if present).
- The API key can be either a Management key or regular API key. Management keys
  cannot make inference calls, making them the safest option for monitoring; made
  read-only at creation time, they also cannot make any changes to your account.
- Consider setting an expiration date on your API key for additional security.

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| `No module named PySide6` | install the packages for your distro, or run `./install.sh --venv`; on Windows run `.\.venv\Scripts\python -m pip install -e .` |
| `libEGL.so.1: cannot open shared object file` | Qt's native libraries are missing; see [Linux system packages](#linux-system-packages) |
| Venv stopped working after an OS upgrade | expected: a project venv symlinks `/usr/bin/python3`, so a Python upgrade breaks it. Re-run `./install.sh --venv`, or use native mode |
| Nothing happens when double-clicking `run.py` | the shebang uses the system Python; use `./run` ("Run as a Program") or the app menu instead |
| `'ortracker'` is not recognized on Windows | run `.\.venv\Scripts\ortracker.exe` directly, or use the optional PyInstaller build |
| Windows taskbar shows the generic Python icon | launch the installed entry point / standalone build rather than a bare `python` process; the app sets its own AppUserModelID and `.ico` icon |
| App opens as a black or blank window | try `QT_QPA_PLATFORM=xcb ortracker` |
| Keyring prompt on every launch | keyring is locked; log out and back in |
| `keyring` backend is `fail` | on GNOME/Hyprland-style desktops install `gnome-keyring` and ensure `pam_gnome_keyring.so auto_start` is in `/etc/pam.d/*`; on KDE Plasma use KWallet instead |
