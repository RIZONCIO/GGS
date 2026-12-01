import logging
from tkinter import messagebox as _messagebox

from utils.config_manager import ConfigManager
from utils.sound_manager import SoundManager

_LOGGER = logging.getLogger(__name__)


def _play_sound(event):
    try:
        return SoundManager.get_instance().play(event)
    except Exception:
        _LOGGER.exception("Unable to initialize audio for event '%s'", event)
        return False


def play_sound(event):
    return _play_sound(event)


class _SoundAwareMessageBox:
    def showinfo(self, *args, **kwargs):
        _play_sound("notification")
        return _messagebox.showinfo(*args, **kwargs)

    def showwarning(self, *args, **kwargs):
        _play_sound("security_warning")
        return _messagebox.showwarning(*args, **kwargs)

    def showerror(self, *args, **kwargs):
        _play_sound("error")
        return _messagebox.showerror(*args, **kwargs)

    def __getattr__(self, name):
        return getattr(_messagebox, name)


messagebox = _SoundAwareMessageBox()


def show_info(title, message, parent=None, sound_event="notification"):
    _play_sound(sound_event)
    if ConfigManager.get_instance().get("notify_actions", True):
        _messagebox.showinfo(title, message, parent=parent)


def update_status(status_bar, message):
    if ConfigManager.get_instance().get("notify_actions", True):
        status_bar.update_status(message)
