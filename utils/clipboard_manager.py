import pyperclip


class ClipboardManager:
    def __init__(self, scheduler, config_manager, on_error=None):
        self.scheduler = scheduler
        self.config_manager = config_manager
        self.on_error = on_error
        self._clear_callback = None
        self._owned_sensitive_text = None

    def copy(self, text: str, sensitive: bool = False):
        pyperclip.copy(text)
        self._cancel_pending_clear()

        timeout = self.config_manager.get("auto_clear_clipboard_seconds", 30)
        self._owned_sensitive_text = text if sensitive else None
        if self._owned_sensitive_text is not None and timeout > 0:
            self._clear_callback = self.scheduler.after(
                timeout * 1000,
                lambda: self._clear_if_unchanged(self._owned_sensitive_text),
            )

    def cancel_pending_clear(self):
        self._cancel_pending_clear()

    def clear_owned_sensitive(self):
        if self._owned_sensitive_text is None:
            return
        self._cancel_pending_clear()
        self._clear_if_unchanged(self._owned_sensitive_text)

    def _cancel_pending_clear(self):
        if self._clear_callback is not None:
            self.scheduler.after_cancel(self._clear_callback)
            self._clear_callback = None

    def _clear_if_unchanged(self, copied_text: str):
        self._clear_callback = None
        try:
            if pyperclip.paste() == copied_text:
                pyperclip.copy("")
            self._owned_sensitive_text = None
        except Exception as error:
            if self.on_error is not None:
                self.on_error(error)
            else:
                raise
