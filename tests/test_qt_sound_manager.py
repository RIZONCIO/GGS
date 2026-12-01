"""Tests for QtSoundManager lifecycle, Shiboken safety, and audio events."""

import os
import time
import wave
from pathlib import Path
from unittest.mock import MagicMock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QObject, QUrl
from PySide6.QtMultimedia import QSoundEffect
from PySide6.QtWidgets import QApplication
from shiboken6 import isValid

from ui.qt.sound_manager import QtSoundManager
from utils.sound_manager import SoundManager


class MockConfigManager:
    def __init__(self, values=None):
        self.values = {
            "sound_effects_enabled": True,
            "sound_volume": 50,
        }
        if values:
            self.values.update(values)

    def get(self, key, default=None):
        return self.values.get(key, default)

    def set(self, key, value):
        self.values[key] = value


def create_test_wav(path, duration_seconds=0.1):
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(8000)
        frames = int(8000 * duration_seconds)
        wav_file.writeframes(b"\x00\x00" * frames)


@pytest.fixture(scope="module")
def application():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture
def sound_environment(tmp_path):
    sound_dir = tmp_path / "sounds"
    sound_dir.mkdir()
    media_dir = tmp_path / "media"
    media_dir.mkdir()

    notification_file = sound_dir / "notification.wav"
    vault_file = sound_dir / "vault_locked.wav"
    create_test_wav(notification_file)
    create_test_wav(vault_file)

    config = MockConfigManager()
    resolver = SoundManager(
        config_manager=config,
        sound_directory=sound_dir,
        media_directory=media_dir,
    )
    return config, resolver, tmp_path


def test_individual_playback(application, sound_environment):
    config, resolver, _ = sound_environment
    mgr = QtSoundManager(config, resolver=resolver)

    assert mgr.play("notification") is True
    assert mgr.last_error is None
    assert len(mgr._active_effects) == 1

    effect = next(iter(mgr._active_effects))
    assert isValid(effect)
    assert effect.volume() == 0.5
    assert effect.loopCount() == 1

    mgr.stop_all()
    assert len(mgr._active_effects) == 0


def test_simultaneous_playback_different_sounds(application, sound_environment):
    config, resolver, _ = sound_environment
    mgr = QtSoundManager(config, resolver=resolver)

    # Play two different sounds
    assert mgr.play("notification") is True
    assert mgr.play("vault_locked") is True

    # Both sounds should be active
    assert len(mgr._active_effects) == 2
    assert len(mgr._effects_pool["notification"]) == 1
    assert len(mgr._effects_pool["vault_locked"]) == 1

    mgr.stop_all()
    assert len(mgr._active_effects) == 0


def test_simultaneous_playback_same_sound(application, sound_environment):
    config, resolver, _ = sound_environment
    mgr = QtSoundManager(config, resolver=resolver)

    # Play the same sound up to MAX_POOL_PER_EVENT (3)
    assert mgr.play("notification") is True
    assert mgr.play("notification") is True
    assert mgr.play("notification") is True

    # Pool should have expanded to accommodate concurrent instances
    assert len(mgr._effects_pool["notification"]) <= mgr.MAX_POOL_PER_EVENT
    assert all(isValid(e) for e in mgr._effects_pool["notification"])

    mgr.stop_all()


def test_repeated_playback_reuses_idle_instances(application, sound_environment):
    config, resolver, _ = sound_environment
    mgr = QtSoundManager(config, resolver=resolver)

    # First playback creates an instance
    assert mgr.play("notification") is True
    first_effect = mgr._effects_pool["notification"][0]

    # Process events to let audio finish
    for _ in range(40):
        application.processEvents()
        time.sleep(0.01)

    # Instance should now be idle
    assert not first_effect.isPlaying()

    # Second playback should reuse the existing idle instance
    assert mgr.play("notification") is True
    assert mgr._effects_pool["notification"][0] is first_effect
    assert len(mgr._effects_pool["notification"]) == 1

    mgr.stop_all()


def test_effect_termination_after_playback(application, sound_environment):
    config, resolver, _ = sound_environment
    mgr = QtSoundManager(config, resolver=resolver)

    assert mgr.play("notification") is True
    effect = next(iter(mgr._active_effects))

    # Allow playback to finish
    for _ in range(40):
        application.processEvents()
        time.sleep(0.01)

    # Once finished, effect is removed from active effects, but preserved in pool
    assert effect not in mgr._active_effects
    assert effect in mgr._effects_pool["notification"]
    assert isValid(effect)

    mgr.stop_all()


def test_sound_switching_during_playback(application, sound_environment):
    config, resolver, _ = sound_environment
    mgr = QtSoundManager(config, resolver=resolver)

    assert mgr.play("notification") is True
    # Switch to vault_locked during playback
    assert mgr.play("vault_locked") is True

    assert len(mgr._active_effects) == 2
    mgr.stop_all()


def test_disabled_sound_effects(application, sound_environment):
    config, resolver, _ = sound_environment
    config.set("sound_effects_enabled", False)
    mgr = QtSoundManager(config, resolver=resolver)

    assert mgr.play("notification") is False
    assert mgr.last_error is None
    assert len(mgr._active_effects) == 0


def test_zero_volume_does_not_play(application, sound_environment):
    config, resolver, _ = sound_environment
    config.set("sound_volume", 0)
    mgr = QtSoundManager(config, resolver=resolver)

    assert mgr.play("notification") is False
    assert mgr.last_error is None


def test_missing_or_invalid_wav_handled_safely(application, sound_environment):
    config, resolver, tmp_path = sound_environment
    mgr = QtSoundManager(config, resolver=resolver)

    # Unknown event
    assert mgr.play("unknown_event") is False
    assert "Evento sonoro desconhecido" in mgr.last_error

    # Missing file
    (tmp_path / "sounds" / "notification.wav").unlink()
    assert mgr.play("notification") is False
    assert "Arquivo WAV ausente ou inválido" in mgr.last_error


def test_audio_device_error_handling(application, sound_environment):
    config, resolver, _ = sound_environment
    mgr = QtSoundManager(config, resolver=resolver)

    errors_received = []
    mgr.playback_error.connect(errors_received.append)

    # Create a dummy effect that reports Status.Error
    class ErrorEffect(QObject):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.playingChanged = MagicMock()
            self.statusChanged = MagicMock()

        def setSource(self, _): pass
        def setLoopCount(self, _): pass
        def setVolume(self, _): pass
        def play(self): pass
        def isPlaying(self): return False
        def status(self): return QSoundEffect.Status.Error
        def deleteLater(self): pass

    mgr.effect_factory = ErrorEffect
    assert mgr.play("notification") is False
    assert len(errors_received) == 1
    assert "O dispositivo de áudio não conseguiu carregar o WAV." in errors_received[0]


def test_stop_all_cleans_up_and_disconnects(application, sound_environment):
    config, resolver, _ = sound_environment
    mgr = QtSoundManager(config, resolver=resolver)

    mgr.play("notification")
    mgr.play("vault_locked")
    assert len(mgr._active_effects) == 2

    mgr.stop_all()
    assert len(mgr._active_effects) == 0
    assert len(mgr._effects_pool) == 0


def test_application_shutdown_with_active_audio(application, sound_environment):
    config, resolver, _ = sound_environment
    mgr = QtSoundManager(config, resolver=resolver)

    # Trigger multiple concurrent plays
    for _ in range(5):
        mgr.play("notification")

    application.processEvents()

    # Simulate shutdown: stop_all and delete manager
    mgr.stop_all()
    application.processEvents()
    del mgr
    application.processEvents()


def test_no_exception_on_deleted_c_plus_plus_object(application, sound_environment):
    config, resolver, _ = sound_environment
    mgr = QtSoundManager(config, resolver=resolver)

    # Create an effect whose C++ object is deleted by deleting its parent
    parent = QObject()
    dead_effect = QSoundEffect(parent)
    del parent  # C++ destructor deletes dead_effect

    assert not isValid(dead_effect)

    # Calling _release_if_finished must not raise RuntimeError: libshiboken
    mgr._release_if_finished(dead_effect)


def test_set_volume_updates_active_and_pooled_effects(application, sound_environment):
    config, resolver, _ = sound_environment
    mgr = QtSoundManager(config, resolver=resolver)

    mgr.play("notification")
    effect = next(iter(mgr._active_effects))
    assert effect.volume() == 0.5

    mgr.set_volume(85)
    assert mgr._volume == 85
    assert effect.volume() == pytest.approx(0.85)

    # Invalid volume ranges
    with pytest.raises(ValueError):
        mgr.set_volume(-1)
    with pytest.raises(ValueError):
        mgr.set_volume(101)
    with pytest.raises(ValueError):
        mgr.set_volume("50")

    mgr.stop_all()
