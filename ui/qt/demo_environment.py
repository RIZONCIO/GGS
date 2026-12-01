"""Centralized demo environment lifecycle manager for contextual tutorials.

Coordinates activating isolated, in-memory demo environments when a tutorial
starts and completely discarding demo data + restoring the real UI when the
tutorial completes, skips, or closes.
"""

from __future__ import annotations

from typing import Callable, Dict, Optional, Protocol

from PySide6.QtWidgets import QWidget

from core.demo_vault import DemoVaultManager
from ui.qt.tutorial_content import TutorialStep


class PageDemoAdapter(Protocol):
    """Protocol implemented by per-page demo environment adapters."""

    def activate(self, page_widget: QWidget) -> None:
        ...

    def prepare_step(self, page_widget: QWidget, step: TutorialStep) -> None:
        ...

    def deactivate(self, page_widget: QWidget) -> None:
        ...


class VaultDemoAdapter:
    """Activates and tears down the isolated in-memory DemoVaultManager on VaultPage."""

    def __init__(self):
        self._demo_manager: Optional[DemoVaultManager] = None

    def activate(self, page_widget: QWidget) -> None:
        if self._demo_manager is not None:
            self._demo_manager.discard()
        self._demo_manager = DemoVaultManager()
        if hasattr(page_widget, "enter_demo_mode"):
            page_widget.enter_demo_mode(self._demo_manager)

    def prepare_step(self, page_widget: QWidget, step: TutorialStep) -> None:
        if step.demo_action == "ensure_entry_selected" and hasattr(
            page_widget, "ensure_demo_entry_selected"
        ):
            page_widget.ensure_demo_entry_selected()

    def deactivate(self, page_widget: QWidget) -> None:
        try:
            if hasattr(page_widget, "exit_demo_mode"):
                page_widget.exit_demo_mode()
        finally:
            if self._demo_manager is not None:
                self._demo_manager.discard()
                self._demo_manager = None


class DemoEnvironmentManager:
    """Central coordinator managing demo environments across application pages."""

    def __init__(self):
        self._factories: Dict[str, Callable[[], PageDemoAdapter]] = {
            "vault": VaultDemoAdapter,
        }
        self._active_page_key: Optional[str] = None
        self._active_page_widget: Optional[QWidget] = None
        self._active_adapter: Optional[PageDemoAdapter] = None

    def register_adapter(
        self, page_key: str, factory: Callable[[], PageDemoAdapter]
    ) -> None:
        """Registers a demo environment adapter factory for a page (future expansion)."""
        self._factories[page_key.lower().strip()] = factory

    def supports_demo(self, page_key: str) -> bool:
        return page_key.lower().strip() in self._factories

    @property
    def active_page_key(self) -> Optional[str]:
        return self._active_page_key

    def is_active(self, page_key: Optional[str] = None) -> bool:
        if self._active_adapter is None:
            return False
        if page_key is None:
            return True
        return self._active_page_key == page_key.lower().strip()

    def activate(self, page_key: str, page_widget: QWidget) -> bool:
        """Activates the isolated demo environment for page_key if registered."""
        norm_key = page_key.lower().strip()
        if self._active_adapter is not None:
            self.deactivate()

        factory = self._factories.get(norm_key)
        if factory is None or page_widget is None:
            return False

        adapter = factory()
        adapter.activate(page_widget)
        self._active_page_key = norm_key
        self._active_page_widget = page_widget
        self._active_adapter = adapter
        return True

    def prepare_step(self, step: TutorialStep) -> None:
        """Allows the active demo adapter to prepare UI state for the upcoming step."""
        if self._active_adapter is not None and self._active_page_widget is not None:
            self._active_adapter.prepare_step(self._active_page_widget, step)

    def deactivate(self, page_key: Optional[str] = None) -> None:
        """Discards active demo data and restores the real page interface."""
        if self._active_adapter is None:
            return
        if page_key is not None and self._active_page_key != page_key.lower().strip():
            return

        adapter = self._active_adapter
        widget = self._active_page_widget
        self._active_adapter = None
        self._active_page_widget = None
        self._active_page_key = None
        if widget is not None:
            adapter.deactivate(widget)
