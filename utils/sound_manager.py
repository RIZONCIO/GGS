"""Windows sound-scheme playback for application events."""

import os
import sys
import threading
import wave
from pathlib import Path

from utils.config_manager import ConfigManager


class SoundManager:
    """Resolve Windows 7 WAVs and play them asynchronously without failing actions."""

    MAX_DURATION_SECONDS = 3.0

    SOUND_FILES = {
        "notification": ("notification.wav", "Windows Balloon.wav"),
        "vault_locked": ("vault_locked.wav", "Windows Logoff Sound.wav"),
        "vault_unlocked": ("vault_unlocked.wav", "Windows Notify System Generic.wav"),
        "password_generated": ("password_generated.wav", "Windows Information Bar.wav"),
        "entry_saved": ("entry_saved.wav", "Windows Notify.wav"),
        "backup_completed": (
            "backup_completed.wav",
            "Windows Notify System Generic.wav",
        ),
        "security_warning": ("security_warning.wav", "Windows Exclamation.wav"),
        "error": ("error.wav", "Windows Critical Stop.wav"),
    }

    EVENT_LABELS = {
        "notification": "Notificação geral",
        "vault_locked": "Cofre bloqueado",
        "vault_unlocked": "Cofre desbloqueado",
        "password_generated": "Senha gerada",
        "entry_saved": "Entrada salva",
        "backup_completed": "Backup concluído",
        "security_warning": "Aviso de segurança",
        "error": "Erro ou operação malsucedida",
    }

    _instance = None
    _instance_lock = threading.Lock()

    def __init__(self, config_manager=None, sound_directory=None, media_directory=None):
        self.config_manager = config_manager or ConfigManager.get_instance()
        project_root = Path(__file__).resolve().parent.parent
        self.sound_directory = Path(
            sound_directory or project_root / "assets" / "sounds" / "windows7"
        )
        windows_root = os.environ.get("WINDIR")
        self.media_directory = Path(
            media_directory or (Path(windows_root) / "Media" if windows_root else "")
        )
        self._lock = threading.Lock()
        self._last_error = None

    @classmethod
    def get_instance(cls):
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    @classmethod
    def reset_instance(cls):
        with cls._instance_lock:
            cls._instance = None

    @property
    def last_error(self):
        return self._last_error

    def _candidate_paths(self, event):
        filenames = self.SOUND_FILES.get(event)
        if filenames is None:
            raise ValueError(f"Evento sonoro desconhecido: {event}")
        return (
            self.sound_directory / filenames[0],
            self.media_directory / filenames[1],
        )

    @staticmethod
    def _is_supported_wave(path):
        try:
            with wave.open(str(path), "rb") as wav_file:
                return (
                    wav_file.getnchannels() > 0
                    and wav_file.getframerate() > 0
                    and wav_file.getnframes() > 0
                    and wav_file.getnframes() / wav_file.getframerate()
                    <= SoundManager.MAX_DURATION_SECONDS
                    and wav_file.getcomptype() == "NONE"
                )
        except (OSError, EOFError, wave.Error):
            return False

    def resolve(self, event):
        for path in self._candidate_paths(event):
            if path.is_file() and self._is_supported_wave(path):
                return path
        return None

    def availability(self):
        """Return the usable WAV path for each event, or None when unavailable."""
        return {event: self.resolve(event) for event in self.SOUND_FILES}

    def play(self, event):
        """Play a mapped event asynchronously; audio failures never escape to callers."""
        try:
            if not self.config_manager.get("sound_effects_enabled", True):
                return False
            path = self.resolve(event)
            if path is None:
                self._last_error = f"Arquivo WAV ausente ou inválido para: {event}"
                return False
            if sys.platform != "win32":
                self._last_error = "Reprodução WAV do Windows indisponível nesta plataforma."
                return False

            import winsound

            with self._lock:
                winsound.PlaySound(
                    str(path),
                    winsound.SND_FILENAME
                    | winsound.SND_ASYNC
                    | winsound.SND_NODEFAULT,
                )
                self._last_error = None
            return True
        except (OSError, RuntimeError, ValueError, ImportError) as error:
            self._last_error = f"Falha ao reproduzir '{event}': {error}"
            return False
