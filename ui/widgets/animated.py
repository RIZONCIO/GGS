"""Small animated and painted widgets shared by the Qt interface."""

from PySide6.QtCore import (
    QEasingCurve,
    QPropertyAnimation,
    QSize,
    Qt,
    QVariantAnimation,
)
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QPushButton, QWidget

from ui.theme.tokens import COLORS


class AnimatedButton(QPushButton):
    """Button with a restrained 140 ms icon-size hover animation."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setIconSize(QSize(16, 16))
        self._icon_animation = QPropertyAnimation(self, b"iconSize", self)
        self._icon_animation.setDuration(140)
        self._icon_animation.setEasingCurve(QEasingCurve.Type.OutCubic)

    def _animate_icon(self, size: QSize):
        if self.icon().isNull():
            return
        self._icon_animation.stop()
        self._icon_animation.setStartValue(self.iconSize())
        self._icon_animation.setEndValue(size)
        self._icon_animation.start()

    def enterEvent(self, event):
        self._animate_icon(QSize(18, 18))
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._animate_icon(QSize(16, 16))
        super().leaveEvent(event)


class StatusIndicator(QWidget):
    """Paint a state dot and label using the shared palette."""

    def __init__(self, text: str = "", active: bool = False, parent=None):
        super().__init__(parent)
        self._text = text
        self._active = active
        self._state_color = QColor(
            COLORS["success"] if active else COLORS["muted"]
        )
        self._state_animation = QVariantAnimation(self)
        self._state_animation.setDuration(150)
        self._state_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._state_animation.valueChanged.connect(self._set_state_color)
        self.setAccessibleName(text)
        self.setMinimumHeight(30)
        self.setMinimumWidth(140)

    def set_status(self, text: str, active: bool):
        self._text = text
        self._active = active
        self._state_animation.stop()
        self._state_animation.setStartValue(self._state_color)
        self._state_animation.setEndValue(
            QColor(COLORS["success"] if active else COLORS["muted"])
        )
        self._state_animation.start()
        self.setAccessibleName(text)
        self.updateGeometry()
        self.update()

    def _set_state_color(self, color):
        self._state_color = color
        self.update()

    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self._text) + 32, 30)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._state_color)
        painter.drawEllipse(10, (self.height() - 8) // 2, 8, 8)
        painter.setPen(QColor(COLORS["text"]))
        painter.drawText(
            25,
            0,
            max(0, self.width() - 30),
            self.height(),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self._text,
        )
