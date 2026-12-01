from unittest.mock import MagicMock, patch
from weakref import WeakSet

import pytest

from ui.main_window import MainWindow
from ui.tabs.vault_tab import VaultTab
from utils.clipboard_manager import ClipboardManager
from utils.config_manager import ConfigManager


class FakeScheduler:
    def __init__(self):
        self.callback = None

    def after(self, delay, callback):
        self.callback = callback
        return "scheduled"

    def after_cancel(self, callback_id):
        self.callback = None

    def run_pending(self):
        callback, self.callback = self.callback, None
        if callback is not None:
            callback()


class FakeVariable:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class FakeConfigManager:
    def __init__(self, values):
        self.values = values

    def get(self, key, default=None):
        return self.values.get(key, default)

    def set(self, key, value):
        self.values[key] = value


def test_clipboard_timeout_clears_only_the_value_copied_by_app(monkeypatch):
    clipboard = {"value": ""}
    monkeypatch.setattr(
        "utils.clipboard_manager.pyperclip.copy",
        lambda value: clipboard.update(value=value),
    )
    monkeypatch.setattr(
        "utils.clipboard_manager.pyperclip.paste",
        lambda: clipboard["value"],
    )
    scheduler = FakeScheduler()
    manager = ClipboardManager(
        scheduler, FakeConfigManager({"auto_clear_clipboard_seconds": 15})
    )

    manager.copy("temporary secret", sensitive=True)
    scheduler.run_pending()
    assert clipboard["value"] == ""

    manager.copy("temporary secret", sensitive=True)
    clipboard["value"] = "user copied something else"
    scheduler.run_pending()
    assert clipboard["value"] == "user copied something else"


def test_config_update_is_persisted_before_becoming_active(tmp_path):
    config_dir = tmp_path / "settings"
    config_dir.mkdir()
    with patch("utils.config_manager.get_pasta_cofre", return_value=str(config_dir)):
        ConfigManager._instance = None
        manager = ConfigManager.get_instance()
        manager.update(
            {
                "auto_lock_minutes": 5,
                "auto_clear_clipboard_seconds": 60,
                "font_size": "large",
                "ui_density": "comfortable",
            }
        )

        ConfigManager._instance = None
        reloaded = ConfigManager.get_instance()
        assert reloaded.get("auto_lock_minutes") == 5
        assert reloaded.get("auto_clear_clipboard_seconds") == 60
        assert reloaded.get("font_size") == "large"
        assert reloaded.get("ui_density") == "comfortable"


def test_config_update_failure_does_not_change_live_preferences(tmp_path, monkeypatch):
    config_dir = tmp_path / "settings"
    config_dir.mkdir()
    with patch("utils.config_manager.get_pasta_cofre", return_value=str(config_dir)):
        ConfigManager._instance = None
        manager = ConfigManager.get_instance()
        original = dict(manager._config)

        def fail_write(_config):
            raise OSError("disk unavailable")

        monkeypatch.setattr(manager, "_write_config", fail_write)
        with pytest.raises(OSError, match="disk unavailable"):
            manager.update({"auto_lock_minutes": 5})

        assert manager._config == original


def test_inactivity_lock_closes_session_and_clears_sensitive_clipboard():
    app = MainWindow.__new__(MainWindow)
    app._inactivity_callback = None
    app.keepass_manager = MagicMock()
    app.keepass_manager.is_database_locked.return_value = False
    app.clipboard_manager = MagicMock()
    app.vault_tab = MagicMock()
    app.vault_tab.current_entries = [{"title": "temporary"}]
    app.vault_tab.vault_tree.get_children.return_value = ["entry-id"]
    app.password_tab = MagicMock()
    app.window = MagicMock()
    app.window.winfo_children.return_value = []
    app.status_bar = MagicMock()

    with patch("ui.main_window.play_sound") as play_sound:
        app._lock_for_inactivity()

    app.keepass_manager.close_database.assert_called_once_with()
    play_sound.assert_called_once_with("vault_locked")
    app.clipboard_manager.clear_owned_sensitive.assert_called_once_with()
    assert app.vault_tab.current_entries == []
    app.vault_tab.vault_tree.delete.assert_called_once_with("entry-id")
    app.password_tab.senha_gerada.set.assert_called_once_with("")
    app.status_bar.update_status.assert_called_once()


def test_refreshing_locked_vault_does_not_prompt_for_authentication():
    manager = MagicMock()
    manager.is_database_locked.return_value = True
    tab = VaultTab.__new__(VaultTab)
    tab.keepass_manager = manager
    tab.vault_tree = MagicMock()
    tab.vault_tree.get_children.return_value = []
    tab.current_entries = [{"title": "stale entry"}]
    tab.status_bar = MagicMock()

    tab.refresh_vault_list()

    assert tab.current_entries == []
    manager.open_database.assert_not_called()
    manager.get_all_entries.assert_not_called()


def test_visual_preferences_are_saved_and_applied_immediately():
    from ui.tabs.settings_tab import SettingsTab

    tab = SettingsTab.__new__(SettingsTab)
    tab.config_mgr = FakeConfigManager(
        {"font_size": "normal", "ui_density": "normal", "show_status_bar": True}
    )
    tab.font_size_var = FakeVariable("large")
    tab.density_var = FakeVariable("comfortable")
    tab.show_status_bar_var = FakeVariable(False)
    tab.main_window_ref = MagicMock()
    tab.status_bar = MagicMock()
    tab.status_bar.status_bar = MagicMock()
    tab.tab_frame = MagicMock()

    tab.on_font_size_changed()
    tab.on_density_changed()
    tab._toggle_status_bar()

    assert tab.config_mgr.get("font_size") == "large"
    assert tab.config_mgr.get("ui_density") == "comfortable"
    assert tab.config_mgr.get("show_status_bar") is False
    assert tab.main_window_ref.apply_runtime_preferences.call_count == 3
    tab.status_bar.status_bar.pack_forget.assert_called_once_with()


def test_visual_preference_write_failure_restores_control_value():
    from ui.tabs.settings_tab import SettingsTab

    tab = SettingsTab.__new__(SettingsTab)
    tab.config_mgr = FakeConfigManager({"font_size": "normal"})
    tab.font_size_var = FakeVariable("large")
    tab.main_window_ref = MagicMock()
    tab.status_bar = MagicMock()
    tab.tab_frame = MagicMock()

    def fail_write(_key, _value):
        raise OSError("profile is read-only")

    tab.config_mgr.set = fail_write
    with patch("ui.tabs.settings_tab.messagebox.showerror") as show_error:
        tab.on_font_size_changed()

    assert tab.font_size_var.get() == "normal"
    tab.main_window_ref.apply_runtime_preferences.assert_not_called()
    show_error.assert_called_once()


def test_map_binding_resolves_string_widget_paths_to_their_toplevel():
    app = MainWindow.__new__(MainWindow)
    dialog = MagicMock()
    dialog.winfo_toplevel.return_value = dialog
    app.window = MagicMock()
    app.window.winfo_exists.return_value = True
    app.window.tk.call.side_effect = lambda *args: (
        1 if args[1] == "exists" else ".dialog"
    )
    app.window.nametowidget.return_value = dialog
    app.window.after_idle.side_effect = lambda callback: callback()
    app._configured_toplevels = WeakSet()
    app._apply_interface_preferences = MagicMock()

    app._on_widget_mapped(MagicMock(widget=".dialog.child"))

    app.window.nametowidget.assert_called_once_with(".dialog")
    app._apply_interface_preferences.assert_called_once_with(dialog)


def test_authentication_reuses_existing_tk_root(monkeypatch):
    from assets import autenticacao_2fa

    existing_root = MagicMock()
    monkeypatch.setattr(autenticacao_2fa.tk, "_default_root", existing_root)
    monkeypatch.setattr(
        autenticacao_2fa.tk,
        "Tk",
        MagicMock(side_effect=AssertionError("unexpected extra Tk root")),
    )

    root, temporary = autenticacao_2fa._get_or_create_master_window()

    assert root is existing_root
    assert temporary is False


def test_main_creates_root_before_initializing_theme_manager(monkeypatch):
    calls = []

    class FakeWindow:
        def withdraw(self):
            pass

        def bind_all(self, *_args, **_kwargs):
            pass

        def bind(self, *_args, **_kwargs):
            pass

    class FakeThemeManager:
        THEME_LIGHT = "w7_light"

        def apply_theme(self, theme):
            calls.append(("theme", theme))

        def _configure_custom_styles(self):
            pass

    class FakeConfig:
        def get(self, key, default=None):
            return {"theme": "w7_dark", "start_minimized": False}.get(key, default)

    def create_window(**kwargs):
        calls.append(("root", kwargs["themename"]))
        return FakeWindow()

    monkeypatch.setattr(
        "ui.main_window.ConfigManager.get_instance", lambda: FakeConfig()
    )
    monkeypatch.setattr(
        "ui.main_window.ttkb.Window", lambda **kwargs: create_window(**kwargs)
    )
    monkeypatch.setattr(
        "ui.main_window.ThemeManager.get_instance", lambda: FakeThemeManager()
    )
    monkeypatch.setattr("ui.main_window.KeePassManager", lambda **_kwargs: MagicMock())
    monkeypatch.setattr(
        "ui.main_window.StartupSplash",
        lambda *_args, **_kwargs: calls.append(("splash", None)),
    )
    monkeypatch.setattr(MainWindow, "setup_window", lambda _self: None)
    monkeypatch.setattr(MainWindow, "create_components", lambda _self: None)
    monkeypatch.setattr(MainWindow, "apply_runtime_preferences", lambda _self: None)

    MainWindow()

    assert calls == [
        ("root", "litera"),
        ("theme", "w7_dark"),
        ("splash", None),
    ]


def test_database_open_plays_unlock_sound():
    app = MainWindow.__new__(MainWindow)
    app._configure_inactivity_lock = MagicMock()
    with patch("ui.main_window.play_sound") as play_sound:
        app._on_database_opened()

    app._configure_inactivity_lock.assert_called_once_with()
    play_sound.assert_called_once_with("vault_unlocked")


def test_sound_setting_toggle_persists_and_restores_on_failure():
    from ui.tabs.settings_tab import SettingsTab

    tab = SettingsTab.__new__(SettingsTab)
    tab.config_mgr = FakeConfigManager({"sound_effects_enabled": True})
    tab.sound_effects_enabled_var = FakeVariable(False)
    tab.status_bar = MagicMock()
    tab.tab_frame = MagicMock()

    tab.on_sound_effects_toggled()

    assert tab.config_mgr.get("sound_effects_enabled") is False
    tab.status_bar.update_status.assert_called_once()

    tab.sound_effects_enabled_var.set(True)

    def fail_write(_key, _value):
        raise OSError("profile is read-only")

    tab.config_mgr.set = fail_write
    with patch("ui.tabs.settings_tab.messagebox.showerror") as show_error:
        tab.on_sound_effects_toggled()

    assert tab.sound_effects_enabled_var.get() is False
    show_error.assert_called_once()


def test_readonly_entry_password_visibility_toggles_and_restores_readonly_state():
    from ui.tabs.vault_tab import _toggle_password_entry

    class FakeEntry:
        def __init__(self):
            self.values = {"state": "readonly", "show": "*"}

        def cget(self, key):
            return self.values[key]

        def configure(self, **kwargs):
            self.values.update(kwargs)

    class FakeButton:
        def __init__(self):
            self.text = None

        def configure(self, **kwargs):
            self.text = kwargs["text"]

    entry = FakeEntry()
    button = FakeButton()

    revealed = _toggle_password_entry(entry, button, False)
    assert revealed is True
    assert entry.values == {"state": "readonly", "show": ""}
    assert button.text == "🔒"

    revealed = _toggle_password_entry(entry, button, revealed)
    assert revealed is False
    assert entry.values == {"state": "readonly", "show": "*"}
    assert button.text == "👁️"
