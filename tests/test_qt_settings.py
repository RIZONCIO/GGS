import json
import os
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Qt
from PySide6.QtMultimedia import QSoundEffect
from PySide6.QtWidgets import QApplication, QDialog, QLabel

from core.authentication_service import AuthenticationService
from core.keepass_manager import KeePassManager
from ui.qt.main_window import MainWindow
from ui.qt.sound_manager import QtSoundManager
from ui.qt.startup_splash import QtStartupSplash
from ui.qt.theme_manager import QtThemeManager, VISUAL_STYLES, stylesheet_for
from utils.config_manager import ConfigManager


@pytest.fixture(scope="module")
def application():
    app = QApplication.instance() or QApplication([])
    yield app


class _FakeSignal:
    def __init__(self):
        self.callbacks = []

    def connect(self, callback):
        self.callbacks.append(callback)


class _FakeEffect:
    def __init__(self, _parent):
        self.playingChanged = _FakeSignal()
        self.statusChanged = _FakeSignal()
        self.source = None
        self.volume = None
        self.loop_count = None
        self.played = False
        self.stopped = False

    def setSource(self, source):
        self.source = source

    def setVolume(self, value):
        self.volume = value

    def setLoopCount(self, count):
        self.loop_count = count

    def play(self):
        self.played = True

    def status(self):
        return QSoundEffect.Status.Loading

    def isPlaying(self):
        return self.played and not self.stopped

    def stop(self):
        self.stopped = True

    def deleteLater(self):
        self.deleted = True


class _Resolver:
    def __init__(self, path):
        self.path = path

    def resolve(self, _event):
        return self.path

    def availability(self):
        return {"notification": self.path}


class _RuntimeConfig:
    def __init__(self, values=None):
        self.values = {
            "theme": "w7_light",
            "qt_visual_style": "aero_glass",
            "font_size": "normal",
            "ui_density": "normal",
            "sound_effects_enabled": True,
            "sound_volume": 50,
            "confirm_on_exit": False,
            "show_status_bar": True,
        }
        if values:
            self.values.update(values)

    def get(self, key, default=None):
        return self.values.get(key, default)

    def set(self, key, value):
        self.values[key] = value


def _create_window(tmp_path, config_values=None):
    with patch("utils.config_manager.get_pasta_cofre", return_value=str(tmp_path)):
        ConfigManager._instance = None
        config_manager = ConfigManager.get_instance()
    config_manager._get_config_path = lambda: str(tmp_path / "app_config.json")
    values = {"confirm_on_exit": False}
    if config_values:
        values.update(config_values)
    config_manager.update(values)
    with patch("core.keepass_manager.get_pasta_cofre", return_value=str(tmp_path)):
        manager = KeePassManager(config_manager=config_manager)
    window = MainWindow(
        config_manager=config_manager,
        keepass_manager=manager,
        authentication_service=AuthenticationService(str(tmp_path)),
    )
    window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
    return window, config_manager


def test_settings_apply_theme_mode_font_and_density_without_cross_overwrite(
    application, tmp_path
):
    window, config = _create_window(
        tmp_path,
        {
            "theme": "w7_dark",
            "font_size": "large",
            "ui_density": "comfortable",
            "visual_style": "frutiger_aero",
        },
    )
    settings = window.settings_page

    assert settings.font_combo.currentData() == "large"
    assert settings.density_combo.currentData() == "comfortable"

    assert config.get("qt_visual_style") == "aero_glass"
    assert config.get("theme") == "w7_dark"
    assert config.get("visual_style") == "frutiger_aero"
    assert 'font-family: "Geist"' in application.styleSheet()
    assert "font-size: 12pt" in application.styleSheet()
    assert "padding: 11px 10px" in application.styleSheet()

    dialog = QDialog(window)
    assert dialog.styleSheet() == ""
    assert "QDialog" in application.styleSheet()
    dialog.close()
    window.close()


def test_settings_page_uses_shared_palette_and_category_navigation(
    application, tmp_path
):
    window, _config = _create_window(tmp_path)
    settings = window.settings_page

    assert settings.categories.count() == 5
    assert [
        settings.category_list.item(index).text()
        for index in range(settings.category_list.count())
    ] == [
        "Aparência",
        "Interface",
        "Notificações",
        "Efeitos sonoros",
        "Comportamento",
    ]
    assert settings.category_list.item(0).icon().isNull() is False
    assert settings.category_list.item(0).data(Qt.ItemDataRole.UserRole) == 0
    assert not any(
        label.text() == "Paleta FortiCore ativa"
        for label in settings.findChildren(QLabel)
    )

    settings.category_list.setCurrentRow(4)
    assert settings.categories.currentIndex() == 4
    assert settings.categories.currentWidget().findChild(
        QLabel, "sectionTitle"
    ).text() == "Comportamento"

    css = application.styleSheet()
    assert "#131224" in css
    assert "#1A182E" in css
    assert "#8B5CF6" in css
    assert "QListWidget#settingsCategoryList" in css
    window.close()


def test_settings_persist_size_interface_and_volume_without_overwriting_legacy(
    application, tmp_path
):
    config_path = tmp_path / "app_config.json"
    original = {
        "theme": "w7_light",
        "visual_style": "frutiger_aero",
        "font_size": "large",
        "ui_density": "compact",
        "legacy_custom_option": "keep-me",
        "confirm_on_exit": False,
    }
    config_path.write_text(json.dumps(original), encoding="utf-8")
    window, config = _create_window(tmp_path)
    settings = window.settings_page
    settings.width_spin.setValue(1240)
    settings.height_spin.setValue(820)
    settings.status_bar_check.setChecked(False)
    settings.volume_slider.setValue(72)
    settings.flush_pending_settings()

    assert config.get("qt_window_width") == 1240
    assert config.get("qt_window_height") == 820
    assert window.width() == 1240
    assert window.height() == 820
    assert window.statusBar().isHidden()
    assert config.get("sound_volume") == 72

    persisted = json.loads(config_path.read_text(encoding="utf-8"))
    assert persisted["legacy_custom_option"] == "keep-me"
    assert persisted["visual_style"] == "frutiger_aero"
    assert persisted["font_size"] == "large"
    assert persisted["ui_density"] == "compact"
    assert persisted["show_status_bar"] is False
    window.close()

    with patch("utils.config_manager.get_pasta_cofre", return_value=str(tmp_path)):
        ConfigManager._instance = None
        reloaded = ConfigManager.get_instance()
    assert reloaded.get("qt_window_width") == 1240
    assert reloaded.get("qt_window_height") == 820
    assert reloaded.get("sound_volume") == 72
    assert reloaded.get("visual_style") == "frutiger_aero"
    ConfigManager._instance = None


def test_qt_sound_is_asynchronous_volume_aware_and_can_be_disabled(tmp_path):
    config = _RuntimeConfig()
    effects = []

    def make_effect(parent):
        effect = _FakeEffect(parent)
        effects.append(effect)
        return effect

    sound = QtSoundManager(
        config,
        resolver=_Resolver(Path(tmp_path / "notification.wav")),
        effect_factory=make_effect,
    )
    assert sound.play("notification")
    effect = effects[0]
    assert effect.played
    assert effect.volume == 0.5
    assert effect.loop_count == 1
    assert effect.source.isLocalFile()

    sound.set_volume(80)
    assert effect.volume == 0.8
    sound.stop_all()
    assert effect.stopped
    assert effect.deleted

    config.set("sound_effects_enabled", False)
    assert not sound.play("notification")
    assert len(effects) == 1


def test_qt_splash_shows_required_motto_and_never_unlocks_cofre(
    application, tmp_path
):
    with patch("utils.config_manager.get_pasta_cofre", return_value=str(tmp_path)):
        ConfigManager._instance = None
        config = ConfigManager.get_instance()
    with patch("core.keepass_manager.get_pasta_cofre", return_value=str(tmp_path)):
        manager = KeePassManager(config_manager=config)
    authentication = AuthenticationService(str(tmp_path))

    splash = QtStartupSplash(config, manager, authentication)
    assert any(
        label.text() == "Sua vida digital, sob sua proteção."
        for label in splash.findChildren(QLabel)
    )
    splash.exec()
    splash.wait_for_checks()

    assert manager.is_database_locked()
    assert any("HMAC-SHA256: disponível" in result for result in splash.results)
    assert any("não aplicável" in result for result in splash.results)
    ConfigManager._instance = None


def test_forticore_style_supports_font_and_density_preferences():
    css = stylesheet_for("forticore_sentinel", font_size="large", density="compact")

    assert list(VISUAL_STYLES) == ["forticore_sentinel"]
    assert "font-size: 12pt" in css
    assert "padding: 5px 10px" in css

