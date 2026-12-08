import os
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLineEdit, QMainWindow

from ui.qt.main_window import (
    PAGE_DEFINITIONS,
    MainWindow,
    PasswordGeneratorPage,
)
from ui.qt.theme_manager import QtThemeManager, VISUAL_STYLES, stylesheet_for
from utils.config_manager import ConfigManager


class MemoryConfig:
    def __init__(self, values=None):
        self.values = {
            "qt_visual_style": "aero_glass",
            "theme": "w7_light",
            "confirm_on_exit": False,
            "mask_passwords_by_default": True,
            "auto_clear_clipboard_seconds": 30,
        }
        if values:
            self.values.update(values)

    def get(self, key, default=None):
        return self.values.get(key, default)

    def set(self, key, value):
        self.values[key] = value


@pytest.fixture(scope="module")
def application():
    app = QApplication.instance() or QApplication([])
    yield app


def test_pilot_has_all_pages_in_required_order_and_navigates(application):
    window = MainWindow(config_manager=MemoryConfig())

    assert window.pages.count() == 7
    assert window.pages.currentIndex() == 0
    assert [button.text().strip() for button in window.navigation_buttons] == [
        label for _, label in PAGE_DEFINITIONS
    ]
    assert all(not button.icon().isNull() for button in window.navigation_buttons)
    assert sum(
        isinstance(widget, QMainWindow)
        for widget in application.topLevelWidgets()
    ) == 1

    for index, button in enumerate(window.navigation_buttons):
        button.click()
        assert window.pages.currentIndex() == index

    assert not window.windowFlags() & Qt.WindowType.FramelessWindowHint
    window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
    window.close()
    application.processEvents()


def test_window_resizes_and_navigation_has_accessible_names(application):
    window = MainWindow(config_manager=MemoryConfig())
    window.resize(760, 520)
    window.show()
    application.processEvents()

    assert window.size().width() == 760
    assert window.size().height() == 520
    assert all(button.accessibleName() for button in window.navigation_buttons)
    assert window.vault_indicator.accessibleName() == "Cofre bloqueado"

    window.resize(1280, 800)
    application.processEvents()
    assert window.size().width() == 1280
    assert window.size().height() == 800
    window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
    window.close()
    application.processEvents()


def test_vault_detail_scroll_viewport_uses_the_shared_dark_background(application):
    window = MainWindow(config_manager=MemoryConfig())
    window.show()
    application.processEvents()

    viewport = window.vault_page.detail_scroll.viewport()
    rendered = viewport.grab().toImage()

    assert viewport.objectName() == "vaultDetailViewport"
    assert rendered.pixelColor(5, 5).name().lower() == "#131224"
    window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
    window.close()
    application.processEvents()


def test_forticore_stylesheet_uses_shared_tokens_without_legacy_identities():
    assert list(VISUAL_STYLES) == ["forticore_sentinel"]
    css = stylesheet_for()

    assert "@BACKGROUND@" not in css
    assert "@PRIMARY_LIGHT@" not in css
    assert "#131224" in css
    assert "#1A182E" in css
    assert "#8B5CF6" in css
    assert "Geist" in css
    assert "JetBrains Mono" in css
    assert "QPushButton" in css
    assert "QLineEdit" in css
    assert "QTableWidget" in css
    assert "Windows 7" not in css
    assert "Windows XP" not in css


def test_theme_applies_forticore_identity_without_rewriting_legacy_preferences(
    application,
):
    config = MemoryConfig({"theme": "w7_dark", "font_size": "large"})
    manager = QtThemeManager(config)

    manager.apply(application, "forticore_sentinel")

    assert config.get("qt_visual_style") == "forticore_sentinel"
    assert config.get("theme") == "w7_dark"
    assert "#131224" in application.styleSheet()
    assert "font-size: 12pt" in application.styleSheet()


def test_qt_visual_style_round_trips_through_config_file(tmp_path):
    with patch("utils.config_manager.get_pasta_cofre", return_value=str(tmp_path)):
        ConfigManager._instance = None
        manager = ConfigManager.get_instance()
        manager.set("qt_visual_style", "luna_silver")

        ConfigManager._instance = None
        reloaded = ConfigManager.get_instance()
        assert reloaded.get("qt_visual_style") == "luna_silver"
        ConfigManager._instance = None


def test_password_generator_uses_existing_secure_service_and_masks_output(application):
    page = PasswordGeneratorPage(MemoryConfig())
    page.length.setValue(20)
    page.generate()

    assert len(page.password.text()) == 20
    assert page.password.echoMode() == QLineEdit.EchoMode.Password


def test_clipboard_timeout_does_not_clear_a_value_replaced_by_the_user(application):
    page = PasswordGeneratorPage(MemoryConfig({"auto_clear_clipboard_seconds": 0}))
    page.password.setText("generated-secret")
    page.copy_password()
    application.clipboard().setText("user copied different text")

    page._clear_owned_clipboard()

    assert application.clipboard().text() == "user copied different text"
    page.clear_sensitive_data()
