"""Application state management with background refresh.

This module ties together the API client, credential storage, and usage
processing. It runs the API calls in a background thread and notifies
registered callbacks when the state changes, so the GUI can update without
blocking.

The module is GUI-agnostic: it accepts an optional ``dispatch`` callable
that is responsible for scheduling listener callbacks on the GUI main
thread.  This keeps ``AppState`` testable and reusable behind any toolkit
(GTK, Qt, asyncio, etc.).
"""

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from enum import Enum
from typing import Callable, Dict, List, Optional

from .api_client import (
    OpenRouterClient,
    OpenRouterError,
    AuthenticationError,
    PermissionError,
    RateLimitError,
    NetworkError,
)
from .config import Config
from .credentials import retrieve_api_key, store_api_key, clear_api_key, has_api_key
from .usage import (
    parse_keys_response,
    parse_activity_response,
    parse_credits_response,
    build_usage_summary,
    utc_date_string,
)
from .models import UsageSummary


def _default_dispatch(callback: Callable) -> None:
    """Default dispatch: call synchronously (used in tests / headless mode)."""
    callback()


class AppStatus(Enum):
    """Application loading/ready/error states."""
    LOADING = "loading"
    READY = "ready"
    ERROR = "error"
    NO_CREDENTIALS = "no_credentials"


class AppState:
    """Manages application state and background refresh.

    Holds the current :class:`UsageSummary` (or error), coordinates API
    calls in a background thread, and notifies listeners via callbacks.

    Parameters
    ----------
    config
        Application configuration object.
    dispatch
        Callable that schedules *callback* to run on the GUI main thread.
        If omitted, callbacks are invoked synchronously (suitable for
        tests or environments without a GUI event loop).
    """

    def __init__(
        self,
        config: Config,
        dispatch: Optional[Callable[[Callable], None]] = None,
    ):
        self._config = config
        self._dispatch = dispatch or _default_dispatch
        self._summary: Optional[UsageSummary] = None
        self._status: AppStatus = AppStatus.NO_CREDENTIALS
        self._status_message: str = ""
        self._last_error: Optional[str] = None
        self._listeners: List[Callable] = []
        self._refresh_timer: Optional[threading.Timer] = None
        self._refresh_lock = threading.Lock()
        self._refreshing = False
        self._refresh_generation = 0
        self._timer_generation = 0
        self._refresh_keys: Dict[int, str] = {}

    # --- Properties ---

    @property
    def status(self) -> AppStatus:
        return self._status

    @property
    def status_message(self) -> str:
        return self._status_message

    @property
    def summary(self) -> Optional[UsageSummary]:
        return self._summary

    @property
    def last_error(self) -> Optional[str]:
        return self._last_error

    @property
    def has_credentials(self) -> bool:
        return has_api_key()

    @property
    def config(self) -> Config:
        return self._config

    # --- Listener management ---

    def add_listener(self, callback: Callable):
        """Register a callback to be called when state changes."""
        self._listeners.append(callback)

    def _notify_listeners(self):
        """Notify all listeners that the state has changed (via dispatch)."""
        for cb in list(self._listeners):
            self._dispatch(cb)

    # --- Credential management ---

    def save_api_key(self, api_key: str) -> bool:
        """Store the API key securely and start a fresh refresh cycle."""
        try:
            store_api_key(api_key)
        except Exception as e:
            self._set_status(AppStatus.ERROR, f"Failed to save API key: {e}")
            return False
        normalized = api_key.strip()
        self._invalidate_refreshes()
        self._start_refresh(normalized)
        return True

    def remove_api_key(self) -> None:
        """Remove the stored API key and invalidate any in-flight refresh."""
        clear_api_key()
        with self._refresh_lock:
            self._refresh_generation += 1
            self._refreshing = False
            self._refresh_keys.clear()
            self._summary = None
            self._status = AppStatus.NO_CREDENTIALS
            self._status_message = "No API key configured"
            self._last_error = None
        self._notify_listeners()

    def _invalidate_refreshes(self) -> None:
        """Discard results from any currently running refresh thread."""
        with self._refresh_lock:
            self._refresh_generation += 1
            self._refreshing = False

    # --- Refresh ---

    def refresh(self):
        """Trigger a background refresh of usage data."""
        api_key = retrieve_api_key()
        if not api_key:
            self._set_status(AppStatus.NO_CREDENTIALS, "No API key configured")
            return
        self._start_refresh(api_key)

    def _start_refresh(self, api_key: str):
        """Start a refresh using an already-retrieved API key."""
        if not api_key:
            self._set_status(AppStatus.NO_CREDENTIALS, "No API key configured")
            return
        with self._refresh_lock:
            if self._refreshing:
                return  # Already refreshing
            self._refreshing = True
            self._refresh_generation += 1
            generation = self._refresh_generation
            self._refresh_keys[generation] = api_key

        self._set_status(AppStatus.LOADING, "Fetching usage data...")

        thread = threading.Thread(
            target=self._do_refresh, args=(generation,), daemon=True)
        thread.start()

    def _do_refresh(self, generation: int):
        """Background worker that fetches data from the API."""
        try:
            self._fetch_usage(generation)
        finally:
            with self._refresh_lock:
                self._refresh_keys.pop(generation, None)
                if generation == self._refresh_generation:
                    self._refreshing = False

    def _is_current(self, generation: int) -> bool:
        with self._refresh_lock:
            return generation == self._refresh_generation

    def _dispatch_if_current(self, generation: int, callback: Callable):
        """Dispatch a state update unless this refresh has been superseded."""
        def wrapped():
            with self._refresh_lock:
                if generation != self._refresh_generation:
                    return
            callback()
        self._dispatch(wrapped)

    def _fetch_usage(self, generation: int):
        with self._refresh_lock:
            api_key = self._refresh_keys.pop(generation, None)
        if api_key is None:
            api_key = retrieve_api_key()
        if not api_key:
            self._dispatch_if_current(generation, lambda: self._set_status(
                AppStatus.NO_CREDENTIALS, "No API key configured"))
            return
        if not self._is_current(generation):
            return

        try:
            utc_today = utc_date_string()
            pool = ThreadPoolExecutor(
                max_workers=3, thread_name_prefix="ortracker-fetch")
            try:
                def call(method: str, *args):
                    if not self._is_current(generation):
                        return None
                    return self._call_client(api_key, method, *args)

                keys_future = pool.submit(call, "list_keys")
                activity_future = pool.submit(call, "get_activity", utc_today)

                def fetch_credits():
                    try:
                        return call("get_credits")
                    except Exception:
                        return None

                credits_future = pool.submit(fetch_credits)

                # Fetch keys (for free model daily requests)
                # Try /keys (Management key), fall back to /key (any API key)
                keys = []
                try:
                    keys_response = keys_future.result()
                    keys = parse_keys_response(keys_response)
                except (PermissionError, AuthenticationError):
                    # /keys failed (needs Management key, or 401 for regular key)
                    # Fall back to /key which works with any valid API key
                    if not self._is_current(generation):
                        return
                    try:
                        key_response = self._call_client(
                            api_key, "get_current_key")
                        key_data = key_response.get("data", {})
                        if isinstance(key_data, dict):
                            # Wrap in list format to match /keys response structure
                            keys = parse_keys_response({"data": [key_data]})
                    except RateLimitError as e:
                        self._dispatch_if_current(
                            generation,
                            lambda e=e: self._handle_rate_limit_error(e))
                        return
                    except (AuthenticationError, PermissionError) as e:
                        # /key also failed — key is truly invalid
                        self._dispatch_if_current(
                            generation,
                            lambda e=e: self._handle_auth_error(e, api_key))
                        return
                    except NetworkError as e:
                        self._dispatch_if_current(
                            generation,
                            lambda e=e: self._handle_network_error(e, api_key))
                        return
                except RateLimitError as e:
                    self._dispatch_if_current(
                        generation,
                        lambda e=e: self._handle_rate_limit_error(e))
                    return
                except NetworkError as e:
                    self._dispatch_if_current(
                        generation,
                        lambda e=e: self._handle_network_error(e, api_key))
                    return

                if not self._is_current(generation):
                    return

                # Fetch activity for today
                activity_items = []
                try:
                    activity_response = activity_future.result()
                    activity_items = parse_activity_response(activity_response)
                except RateLimitError as e:
                    self._dispatch_if_current(
                        generation,
                        lambda e=e: self._handle_rate_limit_error(e))
                    return
                except NetworkError as e:
                    self._dispatch_if_current(
                        generation,
                        lambda e=e: self._handle_network_error(e, api_key))
                    return
                except OpenRouterError:
                    # Activity endpoint may require Management key, have no data for today,
                    # or other non-fatal API error; key data alone is sufficient
                    activity_items = []

                if not self._is_current(generation):
                    return

                # Credits are best effort
                credits_data = None
                try:
                    credits_response = credits_future.result()
                    if isinstance(credits_response, dict):
                        credits_data = parse_credits_response(credits_response)
                except Exception:
                    credits_data = None

                if not self._is_current(generation):
                    return

                summary = build_usage_summary(
                    keys=keys,
                    activity_items=activity_items,
                    credits_data=credits_data,
                    configured_free_limit=self._config.free_model_daily_limit,
                    date_str=utc_today,
                    fetched_at=datetime.now().astimezone(),
                )

                self._dispatch_if_current(
                    generation, lambda: self._set_ready(summary))
            finally:
                pool.shutdown(wait=False, cancel_futures=True)

        except Exception as e:
            self._dispatch_if_current(
                generation,
                lambda e=e, key=api_key: self._set_error(self._redact(str(e), key)))

    def _call_client(self, api_key: str, method: str, *args):
        """Run one API call with a dedicated client/session and close it."""
        client = OpenRouterClient(api_key, self._config.api_base_url)
        try:
            return getattr(client, method)(*args)
        finally:
            close = getattr(client, "close", None)
            if callable(close):
                close()

    def _set_ready(self, summary: UsageSummary):
        with self._refresh_lock:
            self._summary = summary
            self._status = AppStatus.READY
            self._status_message = ""
            self._last_error = None
        self._notify_listeners()

    def _set_error(self, message: str):
        with self._refresh_lock:
            self._status = AppStatus.ERROR
            self._status_message = message
            self._last_error = message
        self._notify_listeners()

    def _set_status(self, status: AppStatus, message: str):
        with self._refresh_lock:
            self._status = status
            self._status_message = message
        self._notify_listeners()

    def _redact(self, message: str, api_key: Optional[str] = None) -> str:
        """Remove the API key from a message before it reaches the GUI.

        Server error bodies are echoed into user-visible text, so a server
        that reflects the key would otherwise render it on screen.

        Refresh workers pass the key captured at the start of their cycle so
        redaction never re-reads the keyring (and cannot miss an old key after
        a mid-refresh rotation).
        """
        if api_key is None:
            try:
                key = retrieve_api_key()
            except Exception:
                key = None
        else:
            key = api_key
        if not key:
            return message
        return message.replace(key, "[REDACTED]")

    def _handle_auth_error(
        self, error: OpenRouterError, api_key: Optional[str] = None
    ):
        """Handle authentication errors - the key may be invalid."""
        message = str(error)
        # Check for expired key message
        if "expired" in message.lower():
            msg = "API key has expired. Please update your credentials in Settings."
        elif "invalid" in message.lower():
            msg = "API key is invalid. Please check your credentials in Settings."
        else:
            msg = f"Authentication error: {message}"
        self._set_error(self._redact(msg, api_key))

    def _handle_network_error(
        self, error: NetworkError, api_key: Optional[str] = None
    ):
        """Handle network errors - keep showing previous data if available."""
        if self._summary is not None:
            # Keep showing last known data but mark as stale
            msg = f"Network error: {error}. Showing last known data. Auto-refresh will retry."
            msg = self._redact(msg, api_key)
            with self._refresh_lock:
                self._status = AppStatus.ERROR
                self._status_message = msg
                self._last_error = msg
            self._notify_listeners()
        else:
            self._set_error(self._redact(str(error), api_key))

    def _handle_rate_limit_error(self, error: RateLimitError):
        """Handle rate limit errors."""
        rl = error.rate_limit
        if rl and rl.retry_after is not None:
            retry_after = max(0, rl.retry_after)
            msg = (
                f"Rate limited by OpenRouter. Retry after {retry_after} "
                "seconds or wait for the next refresh."
            )
        else:
            msg = "Rate limited by OpenRouter. Will retry on next refresh."
        self._set_error(msg)

    # --- Scheduled refresh ---

    def start_auto_refresh(self, refresh_now: bool = True):
        """Start periodic background refresh based on config interval."""
        chain_generation = self._stop_auto_refresh()
        if refresh_now:
            self.refresh()
        self._schedule_timer(chain_generation)

    def _schedule_timer(self, expected_generation: Optional[int] = None):
        """Schedule the next refresh tick using a simple threading.Timer."""
        interval_ms = self._config.refresh_interval_ms
        with self._refresh_lock:
            if (expected_generation is not None
                    and expected_generation != self._timer_generation):
                return False
            generation = self._timer_generation
            timer = threading.Timer(
                interval_ms / 1000.0,
                self._on_timer_tick,
                args=(generation,),
            )
            timer.daemon = True
            self._refresh_timer = timer
            timer.start()
        return True

    def _on_timer_tick(self, generation: int):
        """Timer callback - triggers a refresh and reschedules itself.

        Only reschedules if this tick still belongs to the current timer
        chain. Without the generation check a tick that had already fired
        would reschedule itself alongside the chain that replaced it,
        producing duplicate chains and a refresh rate that drifts upward.
        """
        with self._refresh_lock:
            if generation != self._timer_generation:
                return
        self.refresh()
        self._schedule_timer(generation)

    def _stop_auto_refresh(self):
        """Stop the periodic refresh timer."""
        with self._refresh_lock:
            self._timer_generation += 1
            chain_generation = self._timer_generation
            timer = self._refresh_timer
            self._refresh_timer = None
        if timer is not None:
            timer.cancel()
        return chain_generation

    def update_config_and_restart(self, refresh_now: bool = True):
        """Called when config changes - saves config and restarts auto-refresh."""
        self._config.save()
        self.start_auto_refresh(refresh_now=refresh_now)

    def shutdown(self):
        """Clean up resources and discard any in-flight refresh results."""
        self._stop_auto_refresh()
        self._invalidate_refreshes()
