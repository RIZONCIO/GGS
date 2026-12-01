import sys
import wave
from types import SimpleNamespace

from utils.sound_manager import SoundManager


class FakeConfigManager:
    def __init__(self, enabled=True):
        self.enabled = enabled

    def get(self, key, default=None):
        if key == "sound_effects_enabled":
            return self.enabled
        return default


def write_wave(path):
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(8000)
        wav_file.writeframes(b"\x00\x00" * 80)


def test_play_uses_async_windows_playback_and_prefers_user_file(tmp_path, monkeypatch):
    local_dir = tmp_path / "custom"
    media_dir = tmp_path / "media"
    local_dir.mkdir()
    media_dir.mkdir()
    custom_file = local_dir / "notification.wav"
    system_file = media_dir / "Windows Balloon.wav"
    write_wave(custom_file)
    write_wave(system_file)
    calls = []
    fake_winsound = SimpleNamespace(
        SND_FILENAME=1,
        SND_ASYNC=2,
        SND_NODEFAULT=4,
        PlaySound=lambda path, flags: calls.append((path, flags)),
    )
    monkeypatch.setitem(sys.modules, "winsound", fake_winsound)
    monkeypatch.setattr("utils.sound_manager.sys.platform", "win32")

    manager = SoundManager(
        FakeConfigManager(),
        sound_directory=local_dir,
        media_directory=media_dir,
    )

    assert manager.play("notification") is True
    assert calls == [(str(custom_file), 7)]
    assert manager.last_error is None


def test_play_reports_missing_and_invalid_files_without_raising(tmp_path):
    sound_dir = tmp_path / "sounds"
    media_dir = tmp_path / "media"
    sound_dir.mkdir()
    media_dir.mkdir()
    (sound_dir / "error.wav").write_bytes(b"not a wav")

    manager = SoundManager(
        FakeConfigManager(),
        sound_directory=sound_dir,
        media_directory=media_dir,
    )

    assert manager.play("error") is False
    assert "ausente ou inválido" in manager.last_error
    assert manager.availability()["error"] is None


def test_long_user_supplied_wav_is_rejected(tmp_path):
    sound_dir = tmp_path / "sounds"
    media_dir = tmp_path / "media"
    sound_dir.mkdir()
    media_dir.mkdir()
    long_file = sound_dir / "notification.wav"
    with wave.open(str(long_file), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(8000)
        wav_file.writeframes(b"\x00\x00" * 8000 * 4)

    manager = SoundManager(
        FakeConfigManager(),
        sound_directory=sound_dir,
        media_directory=media_dir,
    )

    assert manager.resolve("notification") is None


def test_disabled_audio_does_not_attempt_playback(tmp_path, monkeypatch):
    local_dir = tmp_path / "custom"
    media_dir = tmp_path / "media"
    local_dir.mkdir()
    media_dir.mkdir()
    write_wave(local_dir / "notification.wav")
    monkeypatch.setattr(
        "utils.sound_manager.sys.platform",
        "win32",
    )
    monkeypatch.setitem(
        sys.modules,
        "winsound",
        SimpleNamespace(
            SND_FILENAME=1,
            SND_ASYNC=2,
            SND_NODEFAULT=4,
            PlaySound=lambda *_args: (_ for _ in ()).throw(
                AssertionError("disabled sound must not play")
            ),
        ),
    )

    manager = SoundManager(
        FakeConfigManager(enabled=False),
        sound_directory=local_dir,
        media_directory=media_dir,
    )

    assert manager.play("notification") is False
    assert manager.last_error is None


def test_play_reports_platform_and_playback_errors(tmp_path, monkeypatch):
    local_dir = tmp_path / "custom"
    media_dir = tmp_path / "media"
    local_dir.mkdir()
    media_dir.mkdir()
    write_wave(local_dir / "notification.wav")
    manager = SoundManager(
        FakeConfigManager(),
        sound_directory=local_dir,
        media_directory=media_dir,
    )

    monkeypatch.setattr("utils.sound_manager.sys.platform", "linux")
    assert manager.play("notification") is False
    assert "indisponível nesta plataforma" in manager.last_error

    monkeypatch.setattr("utils.sound_manager.sys.platform", "win32")
    monkeypatch.setitem(
        sys.modules,
        "winsound",
        SimpleNamespace(
            SND_FILENAME=1,
            SND_ASYNC=2,
            SND_NODEFAULT=4,
            PlaySound=lambda *_args: (_ for _ in ()).throw(
                RuntimeError("device unavailable")
            ),
        ),
    )
    assert manager.play("notification") is False
    assert "device unavailable" in manager.last_error


def test_unknown_event_is_a_reported_playback_failure(tmp_path):
    manager = SoundManager(
        FakeConfigManager(),
        sound_directory=tmp_path / "sounds",
        media_directory=tmp_path / "media",
    )

    assert manager.play("not-a-real-event") is False
    assert "Evento sonoro desconhecido" in manager.last_error


def test_notification_helpers_map_generic_warning_error_and_action_sounds(monkeypatch):
    from utils import notifications

    played = []
    monkeypatch.setattr(notifications, "_play_sound", played.append)
    monkeypatch.setattr(
        notifications,
        "_messagebox",
        SimpleNamespace(
            showinfo=lambda *_a, **_k: None,
            showwarning=lambda *_a, **_k: None,
            showerror=lambda *_a, **_k: None,
        ),
    )

    notifications.show_info(
        "Saved", "Entry saved", sound_event="entry_saved"
    )
    notifications.messagebox.showinfo("Info", "General notification")
    notifications.messagebox.showwarning("Warning", "Security warning")
    notifications.messagebox.showerror("Error", "Operation failed")

    assert played == [
        "entry_saved",
        "notification",
        "security_warning",
        "error",
    ]
