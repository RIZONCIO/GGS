"""Centralized tutorial progress tracking and persistence for FortiCore Sentinel."""

from __future__ import annotations

from typing import Dict, Optional

from ui.qt.tutorial_content import TUTORIAL_DEFINITIONS, get_tutorial_for_page
from utils.config_manager import ConfigManager


class TutorialManager:
    """Controls lifecycle, progress, and persistent state of contextual tutorials.

    Guarantees no sensitive data (passwords, vault info, or contacts) is stored.
    Only keeps boolean completion/dismissal states per page.
    """

    _instance: Optional["TutorialManager"] = None

    CONFIG_ENABLED_KEY = "interactive_tutorials_enabled"
    CONFIG_COMPLETED_KEY = "tutorials_completed"
    CONFIG_DISMISSED_KEY = "tutorials_dismissed"

    def __init__(self, config_manager: Optional[ConfigManager] = None):
        self.config_manager = config_manager or ConfigManager.get_instance()

    @classmethod
    def get_instance(cls, config_manager: Optional[ConfigManager] = None) -> "TutorialManager":
        if cls._instance is None:
            cls._instance = cls(config_manager=config_manager)
        return cls._instance

    def is_enabled(self) -> bool:
        """Checks if interactive tutorials are globally enabled."""
        return bool(self.config_manager.get(self.CONFIG_ENABLED_KEY, True))

    def set_enabled(self, enabled: bool):
        """Enables or disables interactive tutorials globally."""
        self.config_manager.set(self.CONFIG_ENABLED_KEY, bool(enabled))

    def _get_dict(self, key: str) -> Dict[str, bool]:
        data = self.config_manager.get(key, {})
        if not isinstance(data, dict):
            return {}
        return dict(data)

    def is_completed(self, page_key: str) -> bool:
        """Returns True if the tutorial for the given page has been fully completed."""
        return bool(self._get_dict(self.CONFIG_COMPLETED_KEY).get(page_key.lower().strip(), False))

    def is_dismissed(self, page_key: str) -> bool:
        """Returns True if the tutorial was skipped or dismissed without full completion."""
        return bool(self._get_dict(self.CONFIG_DISMISSED_KEY).get(page_key.lower().strip(), False))

    def should_show_tutorial(self, page_key: str) -> bool:
        """Determines if a tutorial should auto-display on first visit."""
        norm_key = page_key.lower().strip()
        if not self.is_enabled():
            return False
        if not get_tutorial_for_page(norm_key):
            return False
        if self.is_completed(norm_key) or self.is_dismissed(norm_key):
            return False
        return True

    def mark_completed(self, page_key: str):
        """Records full completion of the tutorial for the specified page."""
        norm_key = page_key.lower().strip()
        completed = self._get_dict(self.CONFIG_COMPLETED_KEY)
        completed[norm_key] = True
        self.config_manager.set(self.CONFIG_COMPLETED_KEY, completed)

    def mark_dismissed(self, page_key: str):
        """Records that the tutorial was skipped or dismissed."""
        norm_key = page_key.lower().strip()
        dismissed = self._get_dict(self.CONFIG_DISMISSED_KEY)
        dismissed[norm_key] = True
        self.config_manager.set(self.CONFIG_DISMISSED_KEY, dismissed)

    def reset_page(self, page_key: str):
        """Resets progress for a specific page so its tutorial will show again."""
        norm_key = page_key.lower().strip()
        completed = self._get_dict(self.CONFIG_COMPLETED_KEY)
        dismissed = self._get_dict(self.CONFIG_DISMISSED_KEY)
        completed.pop(norm_key, None)
        dismissed.pop(norm_key, None)
        self.config_manager.set(self.CONFIG_COMPLETED_KEY, completed)
        self.config_manager.set(self.CONFIG_DISMISSED_KEY, dismissed)

    def reset_all(self):
        """Resets all tutorials across all pages to unvisited state."""
        self.config_manager.set(self.CONFIG_COMPLETED_KEY, {})
        self.config_manager.set(self.CONFIG_DISMISSED_KEY, {})
