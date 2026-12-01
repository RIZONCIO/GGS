from unittest.mock import MagicMock, patch

from ui.main_window import MainWindow
from ui.tabs.security_tab import SecurityTab
from ui.tabs.settings_tab import SettingsTab


class FakeVariable:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class FakeConfigManager:
    def __init__(self):
        self.values = {
            "font_size": "normal",
            "ui_density": "normal",
            "show_status_bar": True,
            "confirm_on_exit": True,
            "mask_passwords_by_default": True,
            "auto_backup": True,
            "auto_clear_clipboard_seconds": 30,
            "notify_actions": True,
            "start_minimized": False,
            "auto_lock_minutes": 15,
            "lock_on_minimize": False,
            "clear_search_on_close": True,
        }

    def get(self, key, default=None):
        return self.values.get(key, default)


def test_settings_variable_refresh_preserves_widget_bindings():
    settings = SettingsTab.__new__(SettingsTab)
    settings.config_mgr = FakeConfigManager()
    settings.tm = type("Theme", (), {"get_current_theme": lambda self: "w7_light"})()

    with (
        patch("ui.tabs.settings_tab.tk.StringVar", side_effect=FakeVariable),
        patch("ui.tabs.settings_tab.tk.BooleanVar", side_effect=FakeVariable),
        patch("ui.tabs.settings_tab.tk.IntVar", side_effect=FakeVariable),
    ):
        settings._init_variables()
        original_variables = {
            name: getattr(settings, name)
            for name in (
                "theme_var",
                "font_size_var",
                "density_var",
                "show_status_bar_var",
                "confirm_on_exit_var",
                "mask_passwords_var",
                "auto_backup_var",
                "clipboard_timeout_var",
                "notify_actions_var",
                "start_minimized_var",
                "auto_lock_var",
                "lock_on_minimize_var",
                "clear_search_var",
            )
        }

        settings.config_mgr.values["show_status_bar"] = False
        settings._init_variables()

    assert settings.show_status_bar_var is original_variables["show_status_bar_var"]
    assert settings.show_status_bar_var.get() is False
    assert all(
        getattr(settings, name) is variable
        for name, variable in original_variables.items()
    )


def test_main_window_passes_shared_keepass_manager_to_tabs():
    app = MainWindow.__new__(MainWindow)
    app.notebook = object()
    app.status_bar = object()
    app.keepass_manager = object()
    app.clipboard_manager = object()

    with (
        patch("ui.main_window.VaultTab") as vault_tab,
        patch("ui.main_window.PasswordGeneratorTab") as password_tab,
        patch("ui.main_window.SecurityTab") as security_tab,
        patch("ui.main_window.SettingsTab"),
        patch("ui.main_window.AboutTab"),
        patch("ui.main_window.PhoneCatalogTab") as phone_catalog_tab,
        patch("ui.main_window.ImageGalleryTab") as image_gallery_tab,
    ):
        app.create_tabs()

    vault_tab.assert_called_once_with(
        app.notebook,
        app.status_bar,
        keepass_manager=app.keepass_manager,
        clipboard_manager=app.clipboard_manager,
    )
    password_tab.assert_called_once_with(
        app.notebook,
        app.status_bar,
        keepass_manager=app.keepass_manager,
        clipboard_manager=app.clipboard_manager,
    )
    security_tab.assert_called_once_with(
        app.notebook,
        app.status_bar,
        vault_tab_ref=app.vault_tab,
        keepass_manager=app.keepass_manager,
    )
    phone_catalog_tab.assert_called_once_with(
        app.notebook, app.status_bar, app.keepass_manager
    )
    image_gallery_tab.assert_called_once_with(
        app.notebook, app.status_bar, app.keepass_manager
    )


def test_locked_vault_statistics_do_not_request_another_unlock(tmp_path):
    database_path = tmp_path / "forticore.kdbx"
    database_path.touch()

    manager = MagicMock()
    manager.get_database_path.return_value = str(database_path)
    manager.is_database_locked.return_value = True

    tab = SecurityTab.__new__(SecurityTab)
    tab.keepass_manager = manager
    tab.stats_frame = MagicMock()

    with patch("ui.tabs.security_tab.ttkb.Label") as label:
        tab.update_database_stats()

    manager.get_database_stats.assert_not_called()
    assert "Cofre bloqueado" in label.call_args.kwargs["text"]
