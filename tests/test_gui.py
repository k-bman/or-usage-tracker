"""GUI tests for the Qt6-based PySide6 interface.

Uses pytest-qt to create and interact with widgets in an offscreen
Qt environment so tests are deterministic and headless.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from unittest.mock import Mock
from PySide6.QtWidgets import QApplication, QDialog
from PySide6.QtCore import QRect, QSettings
from PySide6.QtGui import QColor

from ortracker.app_state import AppState
from ortracker.config import Config
from ortracker.gui import MainWindow, SettingsDialog, _apply_dark_theme
from ortracker.models import FreeModelQuota, DailyUsage, UsageSummary


@pytest.fixture
def config():
    return Config()


@pytest.fixture
def app(config):
    """Create a QApplication for testing (Qt must have one instance)."""
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    _apply_dark_theme(config.dark_theme)
    yield app


@pytest.fixture
def state(config, app):
    """Create an AppState connected to the Qt event loop for GUI tests."""
    # Use a synchronous dispatch for test purposes
    app_instance = AppState(config, dispatch=lambda cb: cb())
    yield app_instance


@pytest.fixture
def main_window(app, state):
    """Create a MainWindow for testing."""
    win = MainWindow(app, state)
    win.show()
    yield win


@pytest.fixture
def settings_dialog(main_window, state):
    """Create a SettingsDialog for testing."""
    dialog = SettingsDialog(main_window, state)
    yield dialog


class TestMainWindowCreation:
    """Verify MainWindow initializes correctly."""

    def test_window_title(self, main_window):
        assert main_window.windowTitle() == "OR Usage Tracker"

    def test_window_has_custom_icon(self, main_window):
        assert not main_window.windowIcon().isNull()

    def test_custom_icon_asset_exists(self):
        from ortracker.gui import APP_ICON_PATH

        assert APP_ICON_PATH.is_file()
        assert APP_ICON_PATH.suffix == ".svg"

    def test_windows_icon_asset_is_multi_size_ico(self):
        from ortracker.gui import APP_ICON_ICO_PATH

        assert APP_ICON_ICO_PATH.is_file()
        data = APP_ICON_ICO_PATH.read_bytes()
        assert data[:4] == b"\x00\x00\x01\x00"
        count = int.from_bytes(data[4:6], "little")
        assert count == 7
        sizes = []
        for index in range(count):
            entry = data[6 + index * 16: 6 + (index + 1) * 16]
            width = entry[0] or 256
            height = entry[1] or 256
            sizes.append((width, height))
        assert sizes == [
            (16, 16), (24, 24), (32, 32), (48, 48),
            (64, 64), (128, 128), (256, 256),
        ]

    def test_app_icon_loads_on_windows(self, app, monkeypatch):
        from PySide6.QtCore import QSize
        from ortracker import gui

        monkeypatch.setattr(gui.sys, "platform", "win32")
        icon = gui._app_icon()
        assert not icon.isNull()
        assert QSize(256, 256) in icon.availableSizes()

    def test_window_size(self, main_window):
        assert main_window.width() == 420
        assert main_window.height() == 260

    def test_window_has_minimum_size(self, main_window):
        assert main_window.minimumWidth() >= 360
        assert main_window.minimumHeight() >= 260

    def test_tallest_view_fits_at_minimum_size(self, main_window):
        """No view may need more vertical space than the window allows."""
        main_window.resize(
            main_window.minimumWidth(), main_window.minimumHeight())
        for view in (
            main_window._loading_view,
            main_window._error_view,
            main_window._no_credentials_view,
            main_window._content,
        ):
            view.layout().activate()
            assert view.layout().sizeHint().height() <= main_window._stack.height(), (
                f"{type(view).__name__} needs "
                f"{view.layout().sizeHint().height()}px but stack is only "
                f"{main_window._stack.height()}px"
            )

    def test_stack_has_four_pages(self, main_window):
        """MainWindow should have loading, error, no_credentials, content views."""
        assert main_window._stack.count() == 4

    def test_initial_state_is_loading(self, main_window, state):
        """On startup with no listener notification yet, window shows loading."""
        assert main_window._stack.currentWidget() == main_window._loading_view


class TestContentDisplay:
    """Verify usage data renders correctly in the content view."""

    def _make_summary(self):
        return UsageSummary(
            date="2024-01-15",
            free_quota=FreeModelQuota(limit=1000, used=250, remaining=750, source="api"),
            daily_usage=DailyUsage(
                date="2024-01-15",
                free_requests=16,
                total_requests=16,
                spending=0.00,
            ),
            fetched_at=None,
        )

    def test_show_usage_updates_labels(self, main_window):
        summary = self._make_summary()
        main_window._show_usage(summary)
        assert main_window._quota_remaining_label.text() == "750 remaining"
        assert main_window._quota_used_label.text() == "(250 / 1,000)"

    def test_show_usage_progress_bar(self, main_window):
        summary = self._make_summary()
        main_window._show_usage(summary)
        expected_fraction = int((250 / 1000) * 100)
        assert main_window._progress_bar.value() == expected_fraction

    def test_show_usage_spending_label(self, main_window):
        from ortracker.usage import format_currency
        summary = self._make_summary()
        main_window._show_usage(summary)
        assert main_window._stat_spending_label.text() == f"Spending Today: {format_currency(0.00)}"

    def test_show_usage_over_limit(self, main_window):
        summary = UsageSummary(
            date="2024-01-15",
            free_quota=FreeModelQuota(limit=100, used=120, remaining=-20, source="api"),
            daily_usage=DailyUsage(
                date="2024-01-15",
                free_requests=120,
                total_requests=120,
                spending=0.00,
            ),
            fetched_at=None,
        )
        main_window._show_usage(summary)
        assert main_window._quota_remaining_label.text() == "+20 over limit"

    def test_time_format_12h(self, main_window, state):
        """12-hour clock should display AM/PM format."""
        state._config._data["use_24h_clock"] = False
        summary = self._make_summary()
        summary.fetched_at = None  # triggers datetime.now().astimezone()
        main_window._show_usage(summary)
        text = main_window._last_updated_label.text()
        assert "Updated " in text
        assert "AM" in text or "PM" in text  # 12h format includes AM/PM

    def test_time_format_24h(self, main_window, state):
        """24-hour clock should display HH:MM format."""
        state._config._data["use_24h_clock"] = True
        summary = self._make_summary()
        summary.fetched_at = None
        main_window._show_usage(summary)
        text = main_window._last_updated_label.text()
        assert "Updated " in text
        # 24h format has no AM/PM
        assert "AM" not in text and "PM" not in text

    def test_usage_details_and_credits_labels(self, main_window):
        summary = UsageSummary(
            date="2024-01-15",
            free_quota=FreeModelQuota(limit=1000, used=250, remaining=750),
            daily_usage=DailyUsage(
                date="2024-01-15",
                free_requests=5,
                total_requests=10,
                total_tokens=1234,
                spending=0.25,
            ),
            total_credits=100.0,
            total_usage=25.5,
            fetched_at=None,
        )
        main_window._show_usage(summary)
        assert main_window._quota_remaining_label.text() == "750 remaining"
        assert main_window._quota_used_label.text() == "(250 / 1,000)"
        assert not hasattr(main_window, "_stat_usage_label")
        assert not main_window._stat_credits_label.isHidden()
        assert main_window._stat_credits_label.text() == "Credits remaining: $74.50"

    def test_track_free_disabled_hides_quota_and_keeps_spending(
        self, main_window, state
    ):
        state._config.track_free_requests = False
        summary = UsageSummary(
            date="2024-01-15",
            free_quota=FreeModelQuota(limit=1000, used=250, remaining=750),
            daily_usage=DailyUsage(
                date="2024-01-15",
                free_requests=16,
                total_requests=10,
                total_tokens=1234,
                spending=0.25,
            ),
            total_credits=100.0,
            total_usage=25.5,
            fetched_at=None,
        )
        main_window._show_usage(summary)
        assert main_window._quota_card.isHidden()
        assert main_window._stat_spending_label.text() == "Spending Today: $0.25"
        assert main_window._stat_credits_label.text() == "Credits remaining: $74.50"

    def test_track_free_enabled_shows_quota_only(
        self, main_window, state
    ):
        state._config.track_free_requests = True
        summary = UsageSummary(
            date="2024-01-15",
            free_quota=FreeModelQuota(limit=1000, used=250, remaining=750),
            daily_usage=DailyUsage(
                date="2024-01-15",
                free_requests=16,
                total_requests=26,
                total_tokens=1234,
                spending=0.25,
            ),
            fetched_at=None,
        )
        main_window._show_usage(summary)
        assert not main_window._quota_card.isHidden()
        assert main_window._quota_remaining_label.text() == "750 remaining"
        assert main_window._quota_used_label.text() == "(250 / 1,000)"
        assert not hasattr(main_window, "_stat_usage_label")

    def test_track_free_disabled_layout_fits_at_minimum_size(
        self, main_window, state
    ):
        state._config.track_free_requests = False
        main_window._show_usage(
            UsageSummary(
                date="2024-01-15",
                free_quota=FreeModelQuota(
                    limit=1000, used=250, remaining=750),
                daily_usage=DailyUsage(
                    date="2024-01-15",
                    free_requests=16,
                    total_requests=10,
                    total_tokens=1234,
                    spending=0.25,
                ),
                fetched_at=None,
            )
        )
        main_window._switch_to_view("content")
        main_window.resize(
            main_window.minimumWidth(), main_window.minimumHeight())
        QApplication.processEvents()
        assert main_window._content.layout().sizeHint().height() <= (
            main_window._stack.height()
        )
        # Larger views still get a usable minimum height if needed.
        main_window._switch_to_view("no_credentials")
        assert main_window.minimumHeight() == 260
        main_window._switch_to_view("content")
        assert main_window.minimumHeight() < 260

    def test_track_free_disabled_shrinks_window_keeping_row_spacing(
        self, main_window, state
    ):
        summary = UsageSummary(
            date="2024-01-15",
            free_quota=FreeModelQuota(limit=1000, used=250, remaining=750),
            daily_usage=DailyUsage(
                date="2024-01-15",
                free_requests=16,
                total_requests=10,
                total_tokens=1234,
                spending=0.25,
            ),
            total_credits=100.0,
            total_usage=25.5,
            fetched_at=None,
        )
        main_window._switch_to_view("content")
        main_window._show_usage(summary)
        QApplication.processEvents()
        on_height = main_window.height()
        on_gap = (
            main_window._stat_credits_label.geometry().top()
            - main_window._stat_spending_label.geometry().top()
        )
        on_spending_geometry = (
            main_window._stat_spending_label.geometry().getRect())
        on_credits_geometry = (
            main_window._stat_credits_label.geometry().getRect())

        state._config.track_free_requests = False
        main_window._show_usage(summary)
        QApplication.processEvents()
        assert main_window.height() < on_height
        assert main_window.minimumHeight() < 260
        assert main_window._quota_card.isHidden()
        off_gap = (
            main_window._stat_credits_label.geometry().top()
            - main_window._stat_spending_label.geometry().top()
        )
        assert off_gap == on_gap

        state._config.track_free_requests = True
        main_window._show_usage(summary)
        QApplication.processEvents()
        assert main_window.height() == on_height
        assert main_window.minimumHeight() == 260
        assert not main_window._quota_card.isHidden()
        assert main_window._stat_spending_label.geometry().getRect() == (
            on_spending_geometry)
        assert main_window._stat_credits_label.geometry().getRect() == (
            on_credits_geometry)

    def test_bottom_stats_are_stacked_vertically(self, main_window):
        """Footer lines must not collide at the minimum window width."""
        summary = UsageSummary(
            date="2024-01-15",
            free_quota=FreeModelQuota(limit=1000, used=250, remaining=750),
            daily_usage=DailyUsage(
                date="2024-01-15",
                free_requests=16,
                total_requests=10,
                total_tokens=1234,
                spending=0.25,
            ),
            total_credits=100.0,
            total_usage=25.5,
            fetched_at=None,
        )
        main_window._show_usage(summary)
        main_window._show_stale_indicator("Network error")
        main_window._switch_to_view("content")
        main_window.resize(
            main_window.minimumWidth(), main_window.minimumHeight())
        QApplication.processEvents()
        main_window._content.layout().activate()

        labels = [
            main_window._stat_spending_label,
            main_window._stat_credits_label,
            main_window._last_updated_label,
            main_window._stale_warning,
        ]
        for label in labels:
            assert label.isVisible()

        for upper, lower in zip(labels, labels[1:]):
            upper_geo = upper.geometry()
            lower_geo = lower.geometry()
            assert lower_geo.left() == upper_geo.left(), (
                f"{lower.text()!r} is not aligned with {upper.text()!r}"
            )
            assert lower_geo.top() > upper_geo.bottom(), (
                f"{lower.text()!r} overlaps {upper.text()!r}"
            )

    def test_stale_warning_visible_on_error_with_summary(self, main_window, state):
        from ortracker.app_state import AppStatus
        summary = self._make_summary()
        state._summary = summary
        state._status = AppStatus.ERROR
        state._status_message = "Network error"
        main_window._on_state_changed()
        assert not main_window._stale_warning.isHidden()
        assert main_window._stale_warning.text().startswith("⚠")
        assert "Network error" in main_window._stale_warning.text()
        assert main_window._last_updated_label.text().startswith("Updated ")
        state._set_ready(summary)
        assert main_window._stale_warning.isHidden()
        assert main_window._stale_warning.text() == ""


class TestSettingsDialog:
    """Verify SettingsDialog initializes and behaves correctly."""

    def test_dialog_title(self, settings_dialog):
        assert settings_dialog.windowTitle() == "Settings"

    def test_dialog_modal(self, settings_dialog):
        assert settings_dialog.isModal()

    def test_dialog_aligns_tops_with_parent(self, main_window, state):
        """Dialog top aligns with parent; centers align horizontally.

        Vertical centering is impossible here: the dialog is much taller
        than the main window, so centering it would push it off-screen
        and the clamp would park both windows against the same edge.
        """
        avail = QApplication.primaryScreen().availableGeometry()
        pframe = main_window.frameGeometry()
        main_window.move(
            avail.center().x() - pframe.width() // 2,
            avail.center().y() - pframe.height() // 2,
        )
        dialog = SettingsDialog(main_window, state)
        dialog.show()
        dialog._center_on_parent()
        parent_geo = main_window.frameGeometry()
        dialog_geo = dialog.frameGeometry()
        assert dialog_geo.top() == parent_geo.top()
        assert abs(dialog_geo.center().x() - parent_geo.center().x()) <= 1

    @pytest.mark.parametrize("corner", [
        "top_left", "top_right", "bottom_left", "bottom_right"])
    def test_dialog_stays_on_screen_near_edge(self, main_window, state, corner):
        """Clamping keeps the dialog inside the parent's screen.

        The expected screen is the one under the parent, which is what
        the implementation clamps against; using primaryScreen() here
        would mask a multi-monitor mismatch.
        """
        avail = QApplication.primaryScreen().availableGeometry()
        pframe = main_window.frameGeometry()

        if "left" in corner:
            x = avail.left()
        else:
            x = avail.right() - pframe.width()
        if "top" in corner:
            y = avail.top()
        else:
            y = avail.bottom() - pframe.height()
        main_window.move(x, y)

        parent_screen = QApplication.screenAt(main_window.frameGeometry().center())
        if parent_screen is None:
            pytest.skip("main window is not on any screen")

        dialog = SettingsDialog(main_window, state)
        dialog.show()
        dialog._center_on_parent()

        pavail = parent_screen.availableGeometry()
        frame = dialog.frameGeometry()
        assert frame.left() >= pavail.left()
        assert frame.top() >= pavail.top()
        assert frame.right() <= pavail.right()
        assert frame.bottom() <= pavail.bottom()

    def test_has_dark_switch(self, settings_dialog):
        assert hasattr(settings_dialog, "_dark_switch")
        assert isinstance(settings_dialog._dark_switch, type(settings_dialog._dark_switch))

    def test_has_clock_switch(self, settings_dialog):
        assert hasattr(settings_dialog, "_clock_switch")

    def test_has_interval_spin(self, settings_dialog):
        assert hasattr(settings_dialog, "_interval_spin")

    def test_interval_spin_default_10(self, settings_dialog):
        assert settings_dialog._interval_spin.value() == 10

    def test_interval_spin_range(self, settings_dialog):
        from ortracker.config import MAX_REFRESH_INTERVAL_MS
        assert settings_dialog._interval_spin.minimum() == 1
        assert settings_dialog._interval_spin.maximum() == MAX_REFRESH_INTERVAL_MS // 60000

    def test_has_key_entry(self, settings_dialog):
        assert hasattr(settings_dialog, "_key_entry")

    def test_has_track_free_switch(self, settings_dialog):
        assert hasattr(settings_dialog, "_track_free_switch")
        assert settings_dialog._track_free_switch.isChecked() is True

    def test_track_free_switch_matches_config(self, main_window, state):
        state._config.track_free_requests = False
        dialog = SettingsDialog(main_window, state)
        assert dialog._track_free_switch.isChecked() is False

    def test_apply_saves_track_free_setting(
        self, main_window, state, tmp_path
    ):
        state._config._path = tmp_path / "config.json"
        dialog = SettingsDialog(main_window, state)
        dialog._track_free_switch.setChecked(False)
        dialog._on_apply()
        state._stop_auto_refresh()
        assert state.config.track_free_requests is False
        assert Config(path=tmp_path / "config.json").load().track_free_requests is False

    def test_dark_switch_state_matches_config(self, settings_dialog, state):
        settings_dialog._config._data["dark_theme"] = True
        settings_dialog._dark_switch.setChecked(True)
        assert settings_dialog._dark_switch.isChecked() is True

    def test_clock_switch_state_matches_config(self, settings_dialog, state):
        settings_dialog._config._data["use_24h_clock"] = True
        settings_dialog._clock_switch.setChecked(True)
        assert settings_dialog._clock_switch.isChecked() is True

    def test_cancel_reverts_theme_preview(self, main_window, state):
        state._config.dark_theme = True
        dialog = SettingsDialog(main_window, state)
        dialog.show()
        dialog._dark_switch.setChecked(False)
        assert state._config.dark_theme is True
        dialog._on_cancel()
        assert state._config.dark_theme is True
        _apply_dark_theme(True)

    def test_apply_preserves_sub_minute_interval_when_unchanged(
        self, main_window, state, tmp_path
    ):
        state._config._path = tmp_path / "config.json"
        state._config.refresh_interval_ms = 90000
        dialog = SettingsDialog(main_window, state)
        assert dialog._interval_spin.value() == 2
        dialog._dark_switch.setChecked(not state._config.dark_theme)
        dialog._on_apply()
        state._stop_auto_refresh()
        assert state._config.refresh_interval_ms == 90000
        assert dialog.result() == QDialog.DialogCode.Accepted
        assert Config(path=tmp_path / "config.json").load().refresh_interval_ms == 90000

    def test_apply_writes_changed_interval(self, main_window, state, tmp_path):
        state._config._path = tmp_path / "config.json"
        dialog = SettingsDialog(main_window, state)
        dialog._interval_spin.setValue(3)
        dialog._on_apply()
        state._stop_auto_refresh()
        assert state._config.refresh_interval_ms == 180000

    def test_appearance_only_apply_does_not_refresh(
        self, main_window, state, tmp_path, monkeypatch
    ):
        state._config._path = tmp_path / "config.json"
        refresh = Mock()
        monkeypatch.setattr(state, "refresh", refresh)
        dialog = SettingsDialog(main_window, state)
        dialog._dark_switch.setChecked(not state._config.dark_theme)
        dialog._on_apply()
        state._stop_auto_refresh()
        refresh.assert_not_called()

    def test_failed_key_save_blocks_apply(
        self, main_window, state, tmp_path, monkeypatch
    ):
        state._config._path = tmp_path / "config.json"
        monkeypatch.setattr(state, "save_api_key", Mock(return_value=False))
        state._status_message = "Failed to save API key: locked"
        dialog = SettingsDialog(main_window, state)
        dialog._key_entry.setText("sk-or-v1-secret")
        dialog._track_free_switch.setChecked(False)
        dialog._on_apply()
        assert dialog.result() != QDialog.DialogCode.Accepted
        assert state.config.track_free_requests is True
        assert not (tmp_path / "config.json").exists()
        assert "Failed" in dialog._key_status_label.text()
        assert dialog._key_entry.text() == "sk-or-v1-secret"

    def test_save_key_routes_through_state(
        self, settings_dialog, state, monkeypatch
    ):
        save = Mock(return_value=True)
        refresh = Mock()
        monkeypatch.setattr(state, "save_api_key", save)
        monkeypatch.setattr(state, "refresh", refresh)
        monkeypatch.setattr("ortracker.gui.has_api_key", lambda: True)
        settings_dialog._key_entry.setText("  sk-or-v1-new  ")
        settings_dialog._on_save_key()
        save.assert_called_once_with("sk-or-v1-new")
        refresh.assert_not_called()
        assert settings_dialog._key_entry.text() == ""

    def test_clear_key_routes_through_state_once(self, settings_dialog, state):
        remove = Mock()
        original = state.remove_api_key
        state.remove_api_key = remove
        try:
            settings_dialog._key_entry.setText("sk-or-v1-old")
            settings_dialog._on_clear_key()
        finally:
            state.remove_api_key = original
        remove.assert_called_once_with()
        assert settings_dialog._key_entry.text() == ""


class TestQuotaWarningColors:
    """Verify progress bar color changes based on quota usage level."""

    def _make_summary(self, used, limit):
        return UsageSummary(
            date="2024-01-15",
            free_quota=FreeModelQuota(limit=limit, used=used, remaining=limit - used),
            daily_usage=DailyUsage(
                date="2024-01-15",
                free_requests=used,
                total_requests=used,
                spending=0.00,
            ),
            fetched_at=None,
        )

    def test_progress_color_warning(self, main_window):
        """85% usage should be warning (yellow)."""
        summary = self._make_summary(used=850, limit=1000)
        main_window._show_usage(summary)
        stylesheet = main_window._progress_bar.styleSheet()
        assert "#e0a800" in stylesheet

    def test_progress_color_critical(self, main_window):
        """95% usage should be critical (red)."""
        summary = self._make_summary(used=950, limit=1000)
        main_window._show_usage(summary)
        stylesheet = main_window._progress_bar.styleSheet()
        assert "#e02a2a" in stylesheet

    def test_progress_color_normal(self, main_window):
        """50% usage should be normal (green)."""
        summary = self._make_summary(used=500, limit=1000)
        main_window._show_usage(summary)
        stylesheet = main_window._progress_bar.styleSheet()
        assert "#59b258" in stylesheet


class TestStateTransitions:
    """Verify MainWindow responds correctly to AppState changes."""

    def test_loading_state_shows_spinner(self, main_window, state):
        from ortracker.app_state import AppStatus
        state._set_status(AppStatus.LOADING, "Loading...")
        assert main_window._stack.currentWidget() == main_window._loading_view

    def test_loading_with_existing_summary_keeps_content(self, main_window, state):
        from ortracker.app_state import AppStatus
        summary = UsageSummary(
            date="2024-01-15",
            free_quota=FreeModelQuota(limit=1000, used=250, remaining=750),
            daily_usage=DailyUsage(
                date="2024-01-15", free_requests=250, total_requests=250),
        )
        state._summary = summary
        state._set_status(AppStatus.LOADING, "Fetching usage data...")
        assert main_window._stack.currentWidget() == main_window._content
        assert not main_window._stale_warning.isHidden()
        assert "Fetching usage data" in main_window._stale_warning.text()

    def test_no_credentials_state(self, main_window, state):
        from ortracker.app_state import AppStatus
        state._set_status(AppStatus.NO_CREDENTIALS, "No key")
        assert main_window._stack.currentWidget() == main_window._no_credentials_view


class TestDesktopFileName:
    """The desktop entry name doubles as the Wayland app id / window class."""

    def test_desktop_file_name_is_set(self):
        from ortracker.gui import _apply_desktop_file_name
        from PySide6.QtGui import QGuiApplication

        _apply_desktop_file_name()

        assert QGuiApplication.desktopFileName() == "or-usage-tracker"

    def test_desktop_file_name_has_no_extension(self):
        from ortracker.gui import DESKTOP_FILE_NAME

        assert DESKTOP_FILE_NAME == "or-usage-tracker"
        assert not DESKTOP_FILE_NAME.endswith(".desktop")

    def test_desktop_entry_uses_custom_icon(self):
        from pathlib import Path

        desktop = Path(__file__).resolve().parent.parent / "or-usage-tracker.desktop"
        assert "Icon=or-usage-tracker" in desktop.read_text()

    def test_windows_app_user_model_id_is_applied(self, app, monkeypatch):
        from types import SimpleNamespace
        import sys
        from ortracker import gui

        calls = []

        class FakeSetter:
            argtypes = None
            restype = None

            def __call__(self, app_id):
                calls.append((self.argtypes, self.restype, app_id))
                return 0

        fake_setter = FakeSetter()
        fake_ctypes = SimpleNamespace(
            windll=SimpleNamespace(
                shell32=SimpleNamespace(
                    SetCurrentProcessExplicitAppUserModelID=fake_setter)),
            c_wchar_p=object,
            c_long=int,
        )
        monkeypatch.setitem(sys.modules, "ctypes", fake_ctypes)
        monkeypatch.setattr(gui.sys, "platform", "win32")
        gui._apply_windows_app_user_model_id()
        assert calls == [([object], int, "k-bman.or-usage-tracker")]

    def test_windows_app_user_model_id_is_noop_elsewhere(self, app, monkeypatch):
        from ortracker import gui

        monkeypatch.setattr(gui.sys, "platform", "linux")
        gui._apply_windows_app_user_model_id()

    def test_tray_icon_size_matches_platform(self):
        import sys
        from ortracker.gui import TRAY_ICON_SIZE

        assert TRAY_ICON_SIZE == (16 if sys.platform == "win32" else 22)


def _summary(used=250, limit=1000, spending=0.0):
    return UsageSummary(
        date="2024-01-15",
        free_quota=FreeModelQuota(limit=limit, used=used, remaining=limit - used),
        daily_usage=DailyUsage(
            date="2024-01-15",
            free_requests=used,
            total_requests=used,
            spending=spending,
        ),
        fetched_at=None,
    )


def _ring_color(pixmap):
    image = pixmap.toImage()
    ratio = pixmap.devicePixelRatio()
    size = pixmap.width() / ratio
    margin = size * 0.16
    radius = (size - 2 * margin) / 2
    return image.pixelColor(
        round((size / 2 + radius) * ratio),
        round((size / 2) * ratio),
    )


class TestTrayIconAppearance:
    """The tray icon is a quota ring colored by quota state."""

    def test_pixmap_has_requested_size(self, app):
        from ortracker.gui import _tray_pixmap, TRAY_ICON_SIZE

        pixmap = _tray_pixmap("#59b258")
        assert not pixmap.isNull()
        # Logical size is what the host lays out; device pixels may be more.
        assert pixmap.width() / pixmap.devicePixelRatio() == TRAY_ICON_SIZE

    @pytest.mark.parametrize(
        "color",
        ["#59b258", "#e0a800", "#e02a2a", "#666666"],
    )
    def test_pixmap_uses_requested_color(self, app, color):
        from ortracker.gui import _tray_pixmap

        pixmap = _tray_pixmap(color)
        center = _ring_color(pixmap)
        expected = QColor(color)
        assert abs(center.red() - expected.red()) <= 2
        assert abs(center.green() - expected.green()) <= 2
        assert abs(center.blue() - expected.blue()) <= 2

    def test_colors_differ_per_level(self, app):
        from ortracker.gui import (
            _tray_pixmap,
            TRAY_COLOR_CRITICAL,
            TRAY_COLOR_IDLE,
            TRAY_COLOR_NORMAL,
            TRAY_COLOR_WARNING,
        )

        colors = {
            _ring_color(_tray_pixmap(c)).name()
            for c in (
                TRAY_COLOR_NORMAL,
                TRAY_COLOR_WARNING,
                TRAY_COLOR_CRITICAL,
                TRAY_COLOR_IDLE,
            )
        }
        assert len(colors) == 4


class TestTrayPresentation:
    """Mapping of app state to tray color and tooltip."""

    def test_normal_usage_is_green(self, app):
        from ortracker.app_state import AppStatus
        from ortracker.gui import _tray_presentation, TRAY_COLOR_NORMAL

        color, tooltip = _tray_presentation(AppStatus.READY, _summary(used=250))
        assert color == TRAY_COLOR_NORMAL
        assert "750 free requests remaining" in tooltip
        assert "(250 / 1,000)" in tooltip

    def test_warning_usage_is_amber(self, app):
        from ortracker.app_state import AppStatus
        from ortracker.gui import _tray_presentation, TRAY_COLOR_WARNING

        color, _ = _tray_presentation(AppStatus.READY, _summary(used=850))
        assert color == TRAY_COLOR_WARNING

    def test_critical_usage_is_red(self, app):
        from ortracker.app_state import AppStatus
        from ortracker.gui import _tray_presentation, TRAY_COLOR_CRITICAL

        color, _ = _tray_presentation(AppStatus.READY, _summary(used=950))
        assert color == TRAY_COLOR_CRITICAL

    def test_exhausted_quota_is_red(self, app):
        from ortracker.app_state import AppStatus
        from ortracker.gui import _tray_presentation, TRAY_COLOR_CRITICAL

        color, _ = _tray_presentation(AppStatus.READY, _summary(used=1000))
        assert color == TRAY_COLOR_CRITICAL

    def test_no_credentials_is_idle(self, app):
        from ortracker.app_state import AppStatus
        from ortracker.gui import _tray_presentation, TRAY_COLOR_IDLE

        color, tooltip = _tray_presentation(AppStatus.NO_CREDENTIALS, None)
        assert color == TRAY_COLOR_IDLE
        assert "no API key" in tooltip

    def test_error_is_critical(self, app):
        from ortracker.app_state import AppStatus
        from ortracker.gui import _tray_presentation, TRAY_COLOR_CRITICAL

        color, tooltip = _tray_presentation(AppStatus.ERROR, None)
        assert color == TRAY_COLOR_CRITICAL
        assert "error" in tooltip.lower()

    def test_error_tooltip_includes_actual_message(self, app):
        from ortracker.app_state import AppStatus
        from ortracker.gui import _tray_presentation, TRAY_COLOR_CRITICAL

        color, tooltip = _tray_presentation(
            AppStatus.ERROR, None, error_message="connection refused")
        assert color == TRAY_COLOR_CRITICAL
        assert "connection refused" in tooltip

    def test_spending_included_in_tooltip(self, app):
        from ortracker.app_state import AppStatus
        from ortracker.gui import _tray_tooltip

        tooltip = _tray_tooltip(AppStatus.READY, _summary(spending=1.25))
        assert "$1.25 today" in tooltip

    def test_tooltip_only_shows_quota_for_free_requests(self, app):
        from ortracker.app_state import AppStatus
        from ortracker.gui import _tray_tooltip

        summary = _summary(used=250, limit=1000)
        summary.daily_usage.free_requests = 3
        summary.daily_usage.total_requests = 10
        tooltip = _tray_tooltip(AppStatus.READY, summary, track_free=True)
        assert "750 free requests remaining (250 / 1,000)" in tooltip
        assert "requests today" not in tooltip
        assert "paid" not in tooltip

        tooltip_off = _tray_tooltip(AppStatus.READY, summary, track_free=False)
        assert "requests today" not in tooltip_off
        assert "free" not in tooltip_off
        assert "paid" not in tooltip_off

    def test_free_tracking_disabled_hides_quota_tooltip(self, app):
        from ortracker.app_state import AppStatus
        from ortracker.gui import _tray_tooltip

        tooltip = _tray_tooltip(
            AppStatus.READY,
            _summary(used=850, spending=1.25),
            track_free=False,
        )
        assert "free requests" not in tooltip
        assert "$1.25 today" in tooltip
        assert "requests today" not in tooltip
        assert "free," not in tooltip
        assert "paid" not in tooltip

    def test_free_tracking_disabled_ignores_quota_color(self, app):
        from ortracker.app_state import AppStatus
        from ortracker.gui import _tray_presentation, TRAY_COLOR_NORMAL

        color, tooltip = _tray_presentation(
            AppStatus.READY,
            _summary(used=1000),
            track_free=False,
        )
        assert color == TRAY_COLOR_NORMAL
        assert "free requests" not in tooltip


class TestTrayMenu:
    """Tray menu contents and callbacks."""

    @pytest.fixture
    def callbacks(self):
        return {
            "on_show": Mock(),
            "on_refresh": Mock(),
            "on_settings": Mock(),
            "on_quit": Mock(),
        }

    @pytest.fixture
    def tray(self, app, callbacks):
        from ortracker.gui import TrayIcon

        icon = TrayIcon(**callbacks)
        yield icon
        icon.hide()

    def test_menu_entries(self, tray):
        assert tray.menu_actions == [
            "Show Dashboard",
            "Refresh Now",
            "Settings…",
            "Quit",
        ]

    def test_show_action(self, tray, callbacks):
        assert tray.trigger("Show Dashboard") is True
        callbacks["on_show"].assert_called_once()

    def test_refresh_action(self, tray, callbacks):
        assert tray.trigger("Refresh Now") is True
        callbacks["on_refresh"].assert_called_once()

    def test_settings_action(self, tray, callbacks):
        assert tray.trigger("Settings…") is True
        callbacks["on_settings"].assert_called_once()

    def test_quit_action(self, tray, callbacks):
        assert tray.trigger("Quit") is True
        callbacks["on_quit"].assert_called_once()

    def test_unknown_action_returns_false(self, tray):
        assert tray.trigger("Nonexistent") is False

    def test_click_shows_window(self, tray, callbacks):
        from PySide6.QtWidgets import QSystemTrayIcon

        tray._on_activated(QSystemTrayIcon.ActivationReason.Trigger)
        callbacks["on_show"].assert_called_once()

    def test_context_click_does_not_show(self, tray, callbacks):
        from PySide6.QtWidgets import QSystemTrayIcon

        tray._on_activated(QSystemTrayIcon.ActivationReason.Context)
        callbacks["on_show"].assert_not_called()

    def test_set_status_sets_icon_and_tooltip(self, tray):
        from ortracker.gui import TRAY_COLOR_WARNING

        tray.set_status(TRAY_COLOR_WARNING, "hello")
        assert tray.toolTip() == "hello"
        assert not tray.icon().isNull()


class TestCloseToTray:
    """Closing the window hides it when a tray icon exists."""

    def test_close_hides_when_tray_available(self, app, state):
        app.hide_on_close = True
        try:
            win = MainWindow(app, state)
            win.show()
            win.close()
            assert not win.isVisible()
        finally:
            app.hide_on_close = False

    def test_close_closes_when_no_tray(self, app, state):
        win = MainWindow(app, state)
        win.show()
        win.close()
        assert not win.isVisible()

    def test_ctrl_q_uses_app_quit_app(self, app, state, monkeypatch):
        win = MainWindow(app, state)
        calls = []
        monkeypatch.setattr(app, "quit_app", lambda: calls.append(True), raising=False)
        win._on_quit_requested()
        assert calls == [True]

    def test_ctrl_q_falls_back_to_quit(self, app, state):
        win = MainWindow(app, state)
        assert getattr(app, "quit_app", None) is None
        win._on_quit_requested()


class TestLaunchVisibility:
    """Window visibility at startup depends on tray availability."""

    def test_tray_and_start_hidden_hides_window(self):
        from ortracker.gui import _should_show_window_on_launch

        assert _should_show_window_on_launch(True, True) is False

    def test_tray_but_default_setting_shows_window(self):
        from ortracker.gui import _should_show_window_on_launch

        assert _should_show_window_on_launch(True, False) is True

    def test_no_tray_always_shows_window(self):
        from ortracker.gui import _should_show_window_on_launch

        assert _should_show_window_on_launch(False, True) is True
        assert _should_show_window_on_launch(False, False) is True


class TestGuiRobustness:
    """Edge cases around Qt globals, app state, and cached rendering."""

    def test_quota_ring_handles_missing_screen(self, app, monkeypatch):
        from types import SimpleNamespace
        from ortracker import gui

        monkeypatch.setattr(
            gui,
            "QGuiApplication",
            SimpleNamespace(
                instance=lambda: object(),
                primaryScreen=lambda: None,
            ),
        )
        pixmap = gui._quota_ring_pixmap(22, "#ffffff")
        assert not pixmap.isNull()
        assert pixmap.devicePixelRatio() == 1.0

    def test_dark_theme_does_not_create_application(self, app, monkeypatch):
        from types import SimpleNamespace
        from ortracker import gui

        monkeypatch.setattr(
            gui, "QApplication",
            SimpleNamespace(instance=lambda: None),
        )
        gui._apply_dark_theme(True)
        gui._apply_dark_theme(False)

    def test_dispatcher_handles_missing_application(self, app, monkeypatch):
        from types import SimpleNamespace
        from ortracker import gui

        monkeypatch.setattr(gui, "_dispatcher", None)
        monkeypatch.setattr(
            gui, "QApplication",
            SimpleNamespace(instance=lambda: None),
        )
        dispatcher = gui._get_dispatcher()
        assert dispatcher is not None
        assert gui._get_dispatcher() is dispatcher

    def test_tooltip_style_is_idempotent(self, app):
        from ortracker.gui import _apply_tooltip_style

        original = app.styleSheet()
        app.setStyleSheet("")
        try:
            _apply_tooltip_style(app)
            once = app.styleSheet()
            _apply_tooltip_style(app)
            assert app.styleSheet() == once
            assert once.count("ortracker-tooltip-style") == 1
        finally:
            app.setStyleSheet(original)

    def test_show_window_only_centers_on_first_show(self, app, monkeypatch):
        from types import SimpleNamespace
        from unittest.mock import patch
        from ortracker.gui import QuotaApplication

        window = Mock()
        window._geometry_restored = False
        fake_app = SimpleNamespace(
            _window=window,
            _window_shown_once=False,
            _center_main_window=Mock(),
        )
        with patch("ortracker.gui.QTimer.singleShot") as single_shot:
            QuotaApplication.show_window(fake_app)
            QuotaApplication.show_window(fake_app)
        single_shot.assert_called_once()
        assert window.show.call_count == 2

    def test_centering_uses_window_own_screen(self, app, monkeypatch):
        from types import SimpleNamespace
        from ortracker.gui import QuotaApplication

        screen = Mock()
        screen.availableGeometry.return_value = QRect(100, 100, 800, 600)
        window = Mock()
        window.screen.return_value = screen
        window.width.return_value = 400
        window.height.return_value = 300
        fake_app = SimpleNamespace(_window=window)
        monkeypatch.setattr(
            QApplication, "primaryScreen", staticmethod(lambda: None))
        QuotaApplication._center_main_window(fake_app)
        window.move.assert_called_once_with(299, 249)

    def test_tray_pixmap_and_app_icon_are_cached(self, app, monkeypatch):
        from ortracker import gui

        first = gui._tray_pixmap("#123456")
        second = gui._tray_pixmap("#123456")
        assert first is second
        monkeypatch.setattr(gui, "_device_pixel_ratio", lambda: 2.0)
        third = gui._tray_pixmap("#123456")
        assert third is not first
        assert gui._app_icon() is gui._app_icon()

    def test_show_usage_skips_unchanged_label_styles(self, main_window, monkeypatch):
        summary = _summary()
        main_window._show_usage(summary)
        calls = []
        monkeypatch.setattr(
            main_window._quota_used_label,
            "setStyleSheet",
            lambda value: calls.append(value),
        )
        main_window._show_usage(summary)
        assert calls == []

        main_window._state.config.dark_theme = not (
            main_window._state.config.dark_theme)
        main_window._show_usage(summary)
        assert len(calls) == 1

    def test_window_geometry_is_restored_from_settings(
        self, app, state, tmp_path
    ):
        settings_path = tmp_path / "settings.ini"
        settings = QSettings(
            str(settings_path), QSettings.Format.IniFormat)
        first = MainWindow(app, state, settings=settings)
        first.resize(500, 320)
        first.move(123, 45)
        first._save_geometry()
        settings.sync()

        second = MainWindow(app, state, settings=settings)
        assert second._geometry_restored is True
        assert second.width() == 500
        assert second.height() == 320
        first.close()
        second.close()

    def test_window_settings_default_to_app_config_dir(
        self, app, tmp_path, monkeypatch
    ):
        from types import SimpleNamespace
        from ortracker import gui

        config_dir = tmp_path / "ortracker-config"
        monkeypatch.setattr(gui, "default_config_dir", lambda: config_dir)
        fake = SimpleNamespace(_settings=None, _settings_path=None)
        settings = gui.QuotaApplication._get_settings(fake)
        assert Path(settings.fileName()) == config_dir / "window.ini"
        assert config_dir.is_dir()
        assert fake._settings is settings

    def test_window_settings_location_and_object_are_injectable(
        self, app, tmp_path
    ):
        from types import SimpleNamespace
        from ortracker import gui

        custom_path = tmp_path / "custom" / "geometry.ini"
        fake = SimpleNamespace(
            _settings=None, _settings_path=custom_path)
        settings = gui.QuotaApplication._get_settings(fake)
        assert Path(settings.fileName()) == custom_path

        injected = QSettings(
            str(tmp_path / "injected.ini"), QSettings.Format.IniFormat)
        fake2 = SimpleNamespace(
            _settings=injected,
            _settings_path=tmp_path / "unused" / "geometry.ini",
        )
        assert gui.QuotaApplication._get_settings(fake2) is injected
        assert not (tmp_path / "unused").exists()

    def test_quota_application_init_does_not_touch_settings_dirs(
        self, tmp_path
    ):
        home = tmp_path / "home"
        xdg_config = tmp_path / "xdg-config"
        appdata = tmp_path / "appdata"
        home.mkdir()
        xdg_config.mkdir()
        appdata.mkdir()

        env = os.environ.copy()
        env.update({
            "HOME": str(home),
            "USERPROFILE": str(home),
            "XDG_CONFIG_HOME": str(xdg_config),
            "APPDATA": str(appdata),
            "LOCALAPPDATA": str(appdata),
            "QT_QPA_PLATFORM": "offscreen",
        })
        repo_dir = Path(__file__).resolve().parent.parent
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "from ortracker.gui import QuotaApplication\n"
                    "app = QuotaApplication([])\n"
                    "assert app._settings is None\n"
                    "print('INIT_OK')\n"
                ),
            ],
            cwd=repo_dir,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        assert "INIT_OK" in result.stdout
        assert list(tmp_path.rglob("*.ini")) == []
        assert not (xdg_config / "ortracker").exists()
        assert not (appdata / "ortracker").exists()
