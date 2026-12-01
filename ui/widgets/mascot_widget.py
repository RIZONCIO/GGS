"""Mascot presentation widgets for FortiCore Sentinel."""

from __future__ import annotations

from typing import Optional, Union

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ui.qt.mascot_manager import MascotManager
from ui.theme.tokens import COLORS


class MascotWidget(QWidget):
    """Clean mascot display preserving transparent background, aspect ratio, and fidelity."""

    def __init__(
        self,
        mascot_key: str,
        size: Union[int, tuple[int, int]] = 48,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.mascot_manager = MascotManager.get_instance()
        self._mascot_key = mascot_key
        if isinstance(size, int):
            self._target_width = size
            self._target_height = size
        else:
            self._target_width, self._target_height = size

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(self._target_width, self._target_height)
        self._pixmap: Optional[QPixmap] = None
        self._reload_pixmap()

    def _reload_pixmap(self):
        # Request at device pixel ratio scale if possible for razor sharp rendering
        dpr = self.devicePixelRatioF() if hasattr(self, "devicePixelRatioF") else 1.0
        w = int(self._target_width * dpr)
        h = int(self._target_height * dpr)
        self._pixmap = self.mascot_manager.get_pixmap(self._mascot_key, width=w, height=h)
        if self._pixmap:
            self._pixmap.setDevicePixelRatio(dpr)
        self.update()

    def set_mascot(self, mascot_key: str):
        self._mascot_key = mascot_key
        self._reload_pixmap()

    def set_mascot_size(self, width: int, height: int):
        self._target_width = width
        self._target_height = height
        self.setFixedSize(width, height)
        self._reload_pixmap()

    def paintEvent(self, event):
        if not self._pixmap or self._pixmap.isNull():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        # Center the pixmap inside the widget bounds
        draw_x = (self.width() - int(self._pixmap.width() / self._pixmap.devicePixelRatio())) // 2
        draw_y = (self.height() - int(self._pixmap.height() / self._pixmap.devicePixelRatio())) // 2
        painter.drawPixmap(draw_x, draw_y, self._pixmap)
        painter.end()


class MascotEmptyState(QFrame):
    """Centered empty-state card featuring the official category mascot."""

    def __init__(
        self,
        mascot_key: str,
        title: str,
        description: str,
        action_button: Optional[QPushButton] = None,
        mascot_size: int = 110,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.setObjectName("mascotEmptyState")
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setContentsMargins(20, 24, 20, 24)
        layout.setSpacing(12)

        self.mascot_widget = MascotWidget(mascot_key, size=mascot_size, parent=self)
        layout.addWidget(self.mascot_widget, 0, Qt.AlignmentFlag.AlignCenter)

        self.title_label = QLabel(title)
        self.title_label.setObjectName("sectionTitle")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.title_label, 0, Qt.AlignmentFlag.AlignCenter)

        self.description_label = QLabel(description)
        self.description_label.setObjectName("mutedText")
        self.description_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.description_label.setWordWrap(True)
        self.description_label.setMaximumWidth(460)
        layout.addWidget(self.description_label, 0, Qt.AlignmentFlag.AlignCenter)

        if action_button:
            layout.addWidget(action_button, 0, Qt.AlignmentFlag.AlignCenter)

    def set_text(self, title: str, description: str):
        self.title_label.setText(title)
        self.description_label.setText(description)

    def setText(self, text: str):
        """Compatibility method for standard QLabel-like interface."""
        self.description_label.setText(text)
