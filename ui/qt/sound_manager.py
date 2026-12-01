"""Asynchronous, volume-aware WAV playback for the Qt pilot with safe object lifecycle."""

from collections import defaultdict
from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtMultimedia import QSoundEffect

try:
    from shiboken6 import isValid
except ImportError:
    def isValid(obj):
        return True

from utils.sound_manager import SoundManager


class QtSoundManager(QObject):
    """Resolve the existing legal/local sound sources and play them with Qt."""

    playback_error = Signal(str)
    MAX_POOL_PER_EVENT = 3

    def __init__(self, config_manager, parent=None, resolver=None, effect_factory=None):
        super().__init__(parent)
        self.config_manager = config_manager
        self.resolver = resolver or SoundManager(config_manager=config_manager)
        self.effect_factory = effect_factory or QSoundEffect
        self._active_effects = set()
        self._effects_pool = defaultdict(list)
        self._last_error = None
        self._volume = config_manager.get("sound_volume", 50)

    @property
    def last_error(self):
        return self._last_error

    def availability(self):
        return self.resolver.availability()

    def set_volume(self, volume):
        if type(volume) is not int or not 0 <= volume <= 100:
            raise ValueError("O volume dos efeitos sonoros deve estar entre 0 e 100.")
        self._volume = volume
        all_effects = set(self._active_effects) | self._all_pooled_effects()
        for effect in all_effects:
            if isValid(effect) and hasattr(effect, "setVolume"):
                effect.setVolume(volume / 100)

    def _all_pooled_effects(self):
        result = set()
        for pool in self._effects_pool.values():
            result.update(pool)
        return result

    def _is_pooled(self, effect):
        return any(effect in pool for pool in self._effects_pool.values())

    def _safe_disconnect(self, effect):
        if not isValid(effect):
            return
        for sig_name in ("playingChanged", "statusChanged"):
            sig = getattr(effect, sig_name, None)
            if sig is not None and hasattr(sig, "disconnect"):
                try:
                    sig.disconnect()
                except (RuntimeError, TypeError):
                    pass

    def _cleanup_effect(self, effect):
        if not isValid(effect):
            return
        self._safe_disconnect(effect)
        self._active_effects.discard(effect)
        for pool in self._effects_pool.values():
            if effect in pool:
                pool.remove(effect)
        if hasattr(effect, "stop"):
            effect.stop()
        if hasattr(effect, "deleteLater"):
            effect.deleteLater()

    def stop_all(self):
        all_effects = set(self._active_effects) | self._all_pooled_effects()
        for effect in tuple(all_effects):
            self._cleanup_effect(effect)
        self._active_effects.clear()
        self._effects_pool.clear()

    def play(self, event):
        if not self.config_manager.get("sound_effects_enabled", True):
            self._last_error = None
            return False

        volume = self._volume
        if volume == 0:
            self._last_error = None
            return False

        try:
            path = self.resolver.resolve(event)
        except ValueError as error:
            self._last_error = str(error)
            return False
        if path is None:
            self._last_error = f"Arquivo WAV ausente ou inválido para: {event}"
            return False

        expected_url = QUrl.fromLocalFile(str(path))
        pool = self._effects_pool[event]

        # Purge any invalid C++ objects from the pool
        for eff in tuple(pool):
            if not isValid(eff):
                pool.remove(eff)
                self._active_effects.discard(eff)

        # Look for an idle effect in the pool
        effect = None
        for eff in pool:
            is_playing = (
                eff.isPlaying()
                if callable(getattr(eff, "isPlaying", None))
                else getattr(eff, "isPlaying", False)
            )
            if not is_playing:
                effect = eff
                break

        # Create a new effect if no idle instance exists and pool has room
        if effect is None and len(pool) < self.MAX_POOL_PER_EVENT:
            try:
                effect = self.effect_factory(self)
                effect.setSource(expected_url)
                effect.setLoopCount(1)
                effect.playingChanged.connect(
                    lambda eff=effect: self._release_if_finished(eff)
                )
                effect.statusChanged.connect(
                    lambda eff=effect: self._release_if_finished(eff)
                )
                pool.append(effect)
            except (OSError, RuntimeError, TypeError, ValueError) as error:
                self._last_error = f"Falha ao reproduzir '{event}': {error}"
                return False

        # If pool is at capacity and all effects are playing, reuse the oldest
        if effect is None and pool:
            effect = pool[0]
            if hasattr(effect, "stop"):
                effect.stop()

        if effect is None:
            self._last_error = f"Falha ao reproduzir '{event}': nenhum efeito disponível"
            return False

        try:
            current_source = (
                effect.source()
                if callable(getattr(effect, "source", None))
                else getattr(effect, "source", None)
            )
            if current_source != expected_url:
                effect.setSource(expected_url)

            effect.setVolume(volume / 100)
            self._active_effects.add(effect)
            effect.play()
            self._last_error = None

            status = (
                effect.status()
                if callable(getattr(effect, "status", None))
                else getattr(effect, "status", None)
            )
            if status == QSoundEffect.Status.Error:
                self._last_error = "O dispositivo de áudio não conseguiu carregar o WAV."
                self.playback_error.emit(self._last_error)
                self._cleanup_effect(effect)
                return False
            return True
        except (OSError, RuntimeError, TypeError, ValueError) as error:
            self._last_error = f"Falha ao reproduzir '{event}': {error}"
            self._cleanup_effect(effect)
            return False

    def _release_if_finished(self, effect):
        if not isValid(effect):
            return

        status = (
            effect.status()
            if callable(getattr(effect, "status", None))
            else getattr(effect, "status", None)
        )
        if status == QSoundEffect.Status.Error:
            if effect in self._active_effects:
                self._last_error = "O dispositivo de áudio não conseguiu carregar o WAV."
                self.playback_error.emit(self._last_error)
            self._cleanup_effect(effect)
            return

        is_playing = (
            effect.isPlaying()
            if callable(getattr(effect, "isPlaying", None))
            else getattr(effect, "isPlaying", False)
        )
        if not is_playing:
            self._active_effects.discard(effect)
            if not self._is_pooled(effect):
                self._cleanup_effect(effect)
