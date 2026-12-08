"""Interactive contextual tutorial overlay with responsive spotlight positioning."""

from __future__ import annotations

from typing import Callable, List, Optional, Tuple

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QRegion
from PySide6.QtWidgets import (
    QAbstractScrollArea,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ui.qt.tutorial_content import TutorialStep
from ui.qt.tutorial_manager import TutorialManager
from ui.theme.tokens import COLORS
from ui.widgets.mascot_widget import MascotWidget
from utils.translations import translate_text


class TutorialCard(QFrame):
    """Floating orientation card with mascot, explanation, and step controls."""

    next_requested = Signal()
    prev_requested = Signal()
    skip_requested = Signal()
    close_requested = Signal()

    DEFAULT_WIDTH = 420
    MIN_WIDTH = 260

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        config_manager=None,
    ):
        super().__init__(parent)
        self.config_manager = config_manager
        self.setObjectName("tutorialCard")
        self.setFixedWidth(self.DEFAULT_WIDTH)
        self.setStyleSheet(
            f"""
            QFrame#tutorialCard {{
                background-color: {COLORS["surface"]};
                border: 2px solid {COLORS["primary"]};
                border-radius: 14px;
            }}
            QLabel#tutorialTitle {{
                color: {COLORS["text"]};
                font-size: 13pt;
                font-weight: 700;
            }}
            QLabel#tutorialContent {{
                color: {COLORS["muted"]};
                font-size: 10pt;
                line-height: 140%;
            }}
            QLabel#tutorialProgress {{
                color: {COLORS["subtle"]};
                font-size: 9pt;
                font-weight: 600;
            }}
            QPushButton#tutorialClose {{
                background-color: transparent;
                border: none;
                color: {COLORS["muted"]};
                font-size: 14pt;
                font-weight: 700;
                padding: 2px 6px;
                border-radius: 6px;
            }}
            QPushButton#tutorialClose:hover {{
                background-color: {COLORS["border"]};
                color: {COLORS["text"]};
            }}
            QPushButton#tutorialSkip {{
                background-color: transparent;
                border: none;
                color: {COLORS["muted"]};
                font-size: 9pt;
                padding: 6px 10px;
                border-radius: 6px;
            }}
            QPushButton#tutorialSkip:hover {{
                color: {COLORS["text"]};
                background-color: {COLORS["border"]};
            }}
            QPushButton#tutorialSecondary {{
                background-color: {COLORS["surface"]};
                border: 1px solid {COLORS["border"]};
                color: {COLORS["text"]};
                padding: 6px 14px;
                border-radius: 8px;
                font-weight: 600;
            }}
            QPushButton#tutorialSecondary:hover {{
                background-color: {COLORS["elevated"]};
                border-color: {COLORS["primary_light"]};
            }}
            QPushButton#tutorialPrimary {{
                background-color: {COLORS["primary"]};
                border: 1px solid {COLORS["primary_hover"]};
                color: {COLORS["white"]};
                padding: 6px 18px;
                border-radius: 8px;
                font-weight: 700;
            }}
            QPushButton#tutorialPrimary:hover {{
                background-color: {COLORS["primary_hover"]};
            }}
            """
        )

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(24)
        shadow.setColor(QColor(0, 0, 0, 180))
        shadow.setOffset(0, 6)
        self.setGraphicsEffect(shadow)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        header_row = QHBoxLayout()
        header_row.setSpacing(12)
        self.mascot_widget = MascotWidget("professor", size=54, parent=self)
        header_row.addWidget(self.mascot_widget)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        self.title_label = QLabel()
        self.title_label.setObjectName("tutorialTitle")
        self.title_label.setWordWrap(True)
        title_col.addWidget(self.title_label)
        self.progress_label = QLabel()
        self.progress_label.setObjectName("tutorialProgress")
        title_col.addWidget(self.progress_label)
        header_row.addLayout(title_col, 1)

        self.close_button = QPushButton("✕")
        self.close_button.setObjectName("tutorialClose")
        self.close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_button.setToolTip("Fechar tutorial (Esc)")
        self.close_button.clicked.connect(self.close_requested.emit)
        header_row.addWidget(self.close_button, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header_row)

        self.content_label = QLabel()
        self.content_label.setObjectName("tutorialContent")
        self.content_label.setWordWrap(True)
        layout.addWidget(self.content_label)

        footer_row = QHBoxLayout()
        footer_row.setContentsMargins(0, 4, 0, 0)
        self.skip_button = QPushButton("Pular tutorial")
        self.skip_button.setObjectName("tutorialSkip")
        self.skip_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.skip_button.clicked.connect(self.skip_requested.emit)
        footer_row.addWidget(self.skip_button)

        footer_row.addStretch(1)

        self.prev_button = QPushButton("Anterior")
        self.prev_button.setObjectName("tutorialSecondary")
        self.prev_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.prev_button.clicked.connect(self.prev_requested.emit)
        footer_row.addWidget(self.prev_button)

        self.next_button = QPushButton("Próximo")
        self.next_button.setObjectName("tutorialPrimary")
        self.next_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.next_button.clicked.connect(self.next_requested.emit)
        footer_row.addWidget(self.next_button)

        layout.addLayout(footer_row)

    def fit_to_bounds(self, max_width: int):
        """Adapts card width to available container width without clipping."""
        target_width = max(self.MIN_WIDTH, min(self.DEFAULT_WIDTH, max_width))
        if self.width() != target_width:
            self.setFixedWidth(target_width)
        self.adjustSize()

    def set_step(
        self,
        step: TutorialStep,
        current_index: int,
        total_steps: int,
        mascot_key: Optional[str] = None,
        is_fallback: bool = False,
    ):
        """Updates the card presentation for the current tutorial step."""
        resolved_mascot = mascot_key or step.mascot_key or "professor"
        self.mascot_widget.set_mascot(resolved_mascot)
        self.title_label.setText(
            translate_text(self.config_manager, step.title)
            if getattr(self, "config_manager", None) is not None
            else step.title
        )
        progress = f"Passo {current_index + 1} de {total_steps}"
        self.progress_label.setText(
            translate_text(self.config_manager, progress)
            if getattr(self, "config_manager", None) is not None
            else progress
        )

        text = step.content
        if is_fallback and step.fallback_text:
            text = f"{text}\n\n(Elemento alternativo: {step.fallback_text})"
        self.content_label.setText(
            translate_text(self.config_manager, text)
            if getattr(self, "config_manager", None) is not None
            else text
        )

        self.prev_button.setVisible(current_index > 0)
        if current_index >= total_steps - 1:
            self.next_button.setText("Concluir")
        else:
            self.next_button.setText("Próximo")
        self.adjustSize()


class TutorialOverlay(QWidget):
    """Contextual spotlight overlay tracking live QWidget positions dynamically."""

    tutorial_completed = Signal()
    tutorial_dismissed = Signal()
    step_changed = Signal(int, object)

    _MIN_VISIBLE_EXTENT = 8
    _HIGHLIGHT_PADDING = 6
    _CARD_MARGIN = 16
    _CARD_SPACING = 14

    def __init__(
        self,
        page_widget: QWidget,
        steps: List[TutorialStep],
        page_key: str = "",
        tutorial_manager: Optional[TutorialManager] = None,
        parent: Optional[QWidget] = None,
        before_step_callback: Optional[Callable[[TutorialStep], None]] = None,
        config_manager=None,
    ):
        anchor = parent or page_widget
        super().__init__(anchor)
        self.page_widget = page_widget
        self.steps = list(steps)
        self.page_key = page_key
        self.tutorial_manager = tutorial_manager or TutorialManager.get_instance()
        self.before_step_callback = before_step_callback
        self.config_manager = config_manager
        self.current_index = 0

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.card = TutorialCard(self, config_manager=config_manager)
        self.card.next_requested.connect(self.next_step)
        self.card.prev_requested.connect(self.prev_step)
        self.card.skip_requested.connect(self.skip_tutorial)
        self.card.close_requested.connect(self.skip_tutorial)

        self._target_rect: Optional[QRect] = None
        self._target_widget: Optional[QWidget] = None
        self._using_fallback_target = False
        self._last_card_fallback: Optional[bool] = None
        self._recalculating = False
        self._is_tearing_down = False
        self._pending_bring_into_view = False
        self._watched_widgets: List[QWidget] = []
        self._watched_scrollbars: List[QWidget] = []
        self._watched_splitters: List[QSplitter] = []
        self._window_ref: Optional[QWidget] = None

        self._recalc_timer = QTimer(self)
        self._recalc_timer.setSingleShot(True)
        self._recalc_timer.setInterval(0)
        self._recalc_timer.timeout.connect(self._on_recalc_timeout)

        self._install_container_watchers()
        self._sync_geometry()
        self.update_step_display()

    def _install_container_watchers(self):
        """Installs event filters on parent, page, and top-level window."""
        for obj in (self.parentWidget(), self.page_widget):
            if obj is not None and obj not in self._watched_widgets:
                obj.installEventFilter(self)
                self._watched_widgets.append(obj)
        win = self.window()
        if win is not None and win is not self and win not in self._watched_widgets:
            self._window_ref = win
            win.installEventFilter(self)
            self._watched_widgets.append(win)

    def _clear_target_watchers(self):
        for sb in self._watched_scrollbars:
            try:
                sb.valueChanged.disconnect(self._on_ancestor_scrolled)
            except (RuntimeError, TypeError):
                pass
        self._watched_scrollbars.clear()

        for sp in self._watched_splitters:
            try:
                sp.splitterMoved.disconnect(self._on_splitter_moved)
            except (RuntimeError, TypeError):
                pass
        self._watched_splitters.clear()

        # Keep container watchers (parent, page, window), remove target-specific ones
        keep = {self.parentWidget(), self.page_widget, self._window_ref}
        remaining = []
        for widget in self._watched_widgets:
            if widget in keep:
                remaining.append(widget)
            else:
                try:
                    widget.removeEventFilter(self)
                except RuntimeError:
                    pass
        self._watched_widgets = remaining

    def _watch_target_hierarchy(self, target: Optional[QWidget]):
        """Watches target widget and any enclosing scroll areas or splitters."""
        self._clear_target_watchers()
        if target is None:
            return
        cursor: Optional[QWidget] = target
        while cursor is not None and cursor is not self:
            if cursor not in self._watched_widgets:
                try:
                    cursor.installEventFilter(self)
                    self._watched_widgets.append(cursor)
                except RuntimeError:
                    break
            if isinstance(cursor, QAbstractScrollArea):
                for sb in (cursor.verticalScrollBar(), cursor.horizontalScrollBar()):
                    if sb is not None and sb not in self._watched_scrollbars:
                        sb.valueChanged.connect(self._on_ancestor_scrolled)
                        self._watched_scrollbars.append(sb)
            if isinstance(cursor, QSplitter) and cursor not in self._watched_splitters:
                cursor.splitterMoved.connect(self._on_splitter_moved)
                self._watched_splitters.append(cursor)
            if cursor == self.page_widget:
                break
            cursor = cursor.parentWidget()

    def _on_ancestor_scrolled(self, *_args):
        self.recalculate_geometry(bring_into_view=False)

    def _on_splitter_moved(self, *_args):
        self.recalculate_geometry(bring_into_view=True)
        self._schedule_recalculate()

    def _schedule_recalculate(self, bring_into_view: bool = False):
        if not getattr(self, "_is_tearing_down", True):
            if bring_into_view:
                self._pending_bring_into_view = True
            self._recalc_timer.start()

    def _on_recalc_timeout(self):
        bring = getattr(self, "_pending_bring_into_view", False)
        self._pending_bring_into_view = False
        self.recalculate_geometry(bring_into_view=bring)

    def _sync_geometry(self):
        """Synchronizes overlay geometry with its parent container."""
        parent = self.parentWidget()
        if parent is not None:
            target_rect = parent.rect()
            if self.geometry() != target_rect:
                self.setGeometry(target_rect)

    def showEvent(self, event):
        super().showEvent(event)
        self._install_container_watchers()
        self.recalculate_geometry(bring_into_view=True)
        self._schedule_recalculate(bring_into_view=True)

    def eventFilter(self, watched, event):
        if getattr(self, "_is_tearing_down", True):
            return False

        etype = event.type()
        if etype in (
            QEvent.Type.Resize,
            QEvent.Type.Move,
            QEvent.Type.Show,
            QEvent.Type.Hide,
            QEvent.Type.LayoutRequest,
            QEvent.Type.WindowStateChange,
        ):
            is_container_resize = watched in (
                self.parentWidget(),
                self.page_widget,
                self._window_ref,
            ) and etype in (
                QEvent.Type.Resize,
                QEvent.Type.WindowStateChange,
                QEvent.Type.Show,
            )
            self.recalculate_geometry(bring_into_view=is_container_resize)
            if etype in (
                QEvent.Type.WindowStateChange,
                QEvent.Type.LayoutRequest,
                QEvent.Type.Resize,
                QEvent.Type.Show,
            ):
                self._schedule_recalculate(bring_into_view=is_container_resize)
        return super().eventFilter(watched, event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.recalculate_geometry(bring_into_view=True)

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key.Key_Right, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.next_step()
            event.accept()
        elif key in (Qt.Key.Key_Left, Qt.Key.Key_Backspace):
            self.prev_step()
            event.accept()
        elif key == Qt.Key.Key_Escape:
            self.skip_tutorial()
            event.accept()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        pos = event.pos()
        if self._target_rect and self._target_rect.adjusted(
            -self._HIGHLIGHT_PADDING,
            -self._HIGHLIGHT_PADDING,
            self._HIGHLIGHT_PADDING,
            self._HIGHLIGHT_PADDING,
        ).contains(pos):
            if self._target_widget and self._is_widget_effectively_visible(self._target_widget):
                event.ignore()
                return
        event.accept()

    def _lookup_attr_path(self, attr_path: Optional[str]) -> Optional[QWidget]:
        if not attr_path or not self.page_widget:
            return None
        current = self.page_widget
        try:
            for part in attr_path.split("."):
                current = getattr(current, part, None)
                if current is None:
                    return None
            if isinstance(current, QWidget):
                return current
        except Exception:
            return None
        return None

    def _is_widget_effectively_visible(self, widget: Optional[QWidget]) -> bool:
        """Checks visibility respecting both explicit hide and ancestor hierarchy."""
        if widget is None or self.page_widget is None:
            return False
        try:
            if widget.isHidden():
                return False
            if self.page_widget.isVisible():
                if not widget.isVisible():
                    return False
            elif not widget.isVisibleTo(self.page_widget):
                return False
            return not widget.rect().isEmpty()
        except RuntimeError:
            return False

    def _bring_target_into_view(self, widget: QWidget):
        """Activates ancestor tabs and scrolls enclosing QScrollAreas so widget is visible."""
        chain: List[QWidget] = []
        cursor = widget
        while cursor is not None and cursor is not self.page_widget:
            chain.append(cursor)
            cursor = cursor.parentWidget()

        # Walk top-down so outer containers open before inner scroll areas calculate positions
        for idx in range(len(chain) - 1, 0, -1):
            child = chain[idx - 1]
            container = chain[idx]
            if isinstance(container, QTabWidget):
                # Switch tab only if child is a direct/indirect page widget inside tab widget
                for tab_idx in range(container.count()):
                    tab_page = container.widget(tab_idx)
                    if tab_page is child or (tab_page is not None and tab_page.isAncestorOf(widget)):
                        if container.currentIndex() != tab_idx:
                            container.setCurrentIndex(tab_idx)
                        break

        for ancestor in chain:
            if isinstance(ancestor, QScrollArea):
                ancestor.ensureWidgetVisible(widget, 28, 28)

    def _resolve_target_widget(self, step: TutorialStep) -> Tuple[Optional[QWidget], bool]:
        """Finds primary or fallback target widget and brings it into view if possible."""
        candidates = []
        if step.target_attr:
            candidates.append((step.target_attr, False))
        if step.fallback_target_attr:
            candidates.append((step.fallback_target_attr, True))

        for attr_path, is_fb in candidates:
            widget = self._lookup_attr_path(attr_path)
            if widget is None:
                continue
            self._bring_target_into_view(widget)
            if self._is_widget_effectively_visible(widget):
                return widget, is_fb
        return None, bool(step.target_attr)

    def _compute_target_rect(self, widget: Optional[QWidget]) -> Optional[QRect]:
        """Computes widget's visible bounding rect in overlay coordinates via mapToGlobal."""
        if widget is None or not self._is_widget_effectively_visible(widget):
            return None
        try:
            local_rect = widget.rect()
            if local_rect.isEmpty():
                return None
            global_top_left = widget.mapToGlobal(local_rect.topLeft())
            overlay_top_left = self.mapFromGlobal(global_top_left)
            rect = QRect(overlay_top_left, local_rect.size())

            # Clip against ancestor viewports (QAbstractScrollArea viewports, page bounds)
            cursor = widget.parentWidget()
            while cursor is not None and cursor is not self:
                parent_of_cursor = cursor.parentWidget()
                is_scroll_viewport = (
                    parent_of_cursor is not None
                    and isinstance(parent_of_cursor, QAbstractScrollArea)
                    and parent_of_cursor.viewport() is cursor
                )
                if is_scroll_viewport or cursor is self.page_widget:
                    anc_rect = cursor.rect()
                    anc_tl = self.mapFromGlobal(cursor.mapToGlobal(anc_rect.topLeft()))
                    anc_overlay_rect = QRect(anc_tl, anc_rect.size())
                    rect = rect.intersected(anc_overlay_rect)
                if cursor is self.page_widget:
                    break
                cursor = parent_of_cursor

            overlay_bounds = self.rect()
            if not overlay_bounds.isEmpty():
                rect = rect.intersected(overlay_bounds)

            if (
                rect.isEmpty()
                or rect.width() < self._MIN_VISIBLE_EXTENT
                or rect.height() < self._MIN_VISIBLE_EXTENT
            ):
                return None
            return rect
        except RuntimeError:
            return None

    def recalculate_geometry(self, bring_into_view: bool = True):
        """Recomputes overlay, highlight rect, card placement, and interactive mask."""
        if (
            self._recalculating
            or self._is_tearing_down
            or not self.steps
            or self.current_index >= len(self.steps)
        ):
            return
        self._recalculating = True
        try:
            self._sync_geometry()

            step = self.steps[self.current_index]
            if self._target_widget is None or not self._is_widget_effectively_visible(self._target_widget):
                resolved, is_fb = self._resolve_target_widget(step)
                if resolved is not self._target_widget:
                    self._target_widget = resolved
                    self._using_fallback_target = is_fb
                    self._watch_target_hierarchy(self._target_widget)
            elif bring_into_view:
                self._bring_target_into_view(self._target_widget)

            self._target_rect = self._compute_target_rect(self._target_widget)
            is_fallback = self._using_fallback_target or (
                bool(step.target_attr) and self._target_rect is None
            )
            if self._last_card_fallback is not is_fallback:
                self._last_card_fallback = is_fallback
                self.card.set_step(
                    step=step,
                    current_index=self.current_index,
                    total_steps=len(self.steps),
                    mascot_key=step.mascot_key,
                    is_fallback=is_fallback,
                )
            self._reposition_card()
            self._update_interactive_mask()
            self.update()
        finally:
            self._recalculating = False

    def update_step_display(self):
        if not self.steps or self.current_index >= len(self.steps):
            self.finish_tutorial()
            return

        step = self.steps[self.current_index]
        if self.before_step_callback is not None:
            try:
                self.before_step_callback(step)
            except Exception:
                pass

        self._sync_geometry()
        self._target_widget, self._using_fallback_target = self._resolve_target_widget(step)
        self._watch_target_hierarchy(self._target_widget)
        self._target_rect = self._compute_target_rect(self._target_widget)

        is_fallback = self._using_fallback_target or (
            bool(step.target_attr) and self._target_rect is None
        )
        self._last_card_fallback = is_fallback
        self.card.set_step(
            step=step,
            current_index=self.current_index,
            total_steps=len(self.steps),
            mascot_key=step.mascot_key,
            is_fallback=is_fallback,
        )
        self._reposition_card()
        self._update_interactive_mask()
        self.update()
        self.setFocus()
        self.step_changed.emit(self.current_index, step)
        self._schedule_recalculate()

    def _reposition_card(self):
        """Places the explanation card smartly around the target without edge clipping."""
        margin = self._CARD_MARGIN
        spacing = self._CARD_SPACING
        overlay_w = max(self.width(), 320)
        overlay_h = max(self.height(), 240)

        self.card.fit_to_bounds(overlay_w - 2 * margin)
        card_w = self.card.width()
        card_h = self.card.height()

        max_x = max(margin, overlay_w - card_w - margin)
        max_y = max(margin, overlay_h - card_h - margin)

        def clamp_x(x: int) -> int:
            return max(margin, min(x, max_x))

        def clamp_y(y: int) -> int:
            return max(margin, min(y, max_y))

        if self._target_rect is None:
            target_x = clamp_x((overlay_w - card_w) // 2)
            target_y = clamp_y((overlay_h - card_h) // 2)
            self.card.move(int(target_x), int(target_y))
            return

        tr = self._target_rect
        padded_tr = tr.adjusted(
            -self._HIGHLIGHT_PADDING,
            -self._HIGHLIGHT_PADDING,
            self._HIGHLIGHT_PADDING,
            self._HIGHLIGHT_PADDING,
        )

        # Candidate rects for each side, strictly clamped inside overlay bounds
        side_candidates = {
            "bottom": QPoint(clamp_x(tr.center().x() - card_w // 2), padded_tr.bottom() + spacing),
            "top": QPoint(clamp_x(tr.center().x() - card_w // 2), padded_tr.top() - spacing - card_h),
            "right": QPoint(padded_tr.right() + spacing, clamp_y(tr.center().y() - card_h // 2)),
            "left": QPoint(padded_tr.left() - spacing - card_w, clamp_y(tr.center().y() - card_h // 2)),
        }

        hint = self.steps[self.current_index].position_hint
        ordered_sides = []
        if hint in side_candidates:
            ordered_sides.append(hint)
        for side in ("bottom", "top", "right", "left"):
            if side not in ordered_sides:
                ordered_sides.append(side)

        bounds = QRect(margin, margin, max(1, overlay_w - 2 * margin), max(1, overlay_h - 2 * margin))
        chosen_pos: Optional[QPoint] = None

        # 1. Pick first side that fits completely inside bounds AND does not overlap target
        for side in ordered_sides:
            pos = side_candidates[side]
            cand_rect = QRect(pos.x(), pos.y(), card_w, card_h)
            if bounds.contains(cand_rect) and not cand_rect.intersects(padded_tr):
                chosen_pos = pos
                break

        # 2. If no side fits cleanly without overlap (e.g., large table or small window),
        # choose among clamped sides + corners whichever minimizes overlap with padded_tr
        if chosen_pos is None:
            fallback_points = [
                QPoint(clamp_x(p.x()), clamp_y(p.y())) for p in side_candidates.values()
            ] + [
                QPoint(margin, margin),
                QPoint(max_x, margin),
                QPoint(margin, max_y),
                QPoint(max_x, max_y),
                QPoint(clamp_x((overlay_w - card_w) // 2), clamp_y((overlay_h - card_h) // 2)),
            ]

            def overlap_area(pt: QPoint) -> int:
                inter = QRect(pt.x(), pt.y(), card_w, card_h).intersected(padded_tr)
                return max(0, inter.width()) * max(0, inter.height())

            chosen_pos = min(fallback_points, key=overlap_area)

        self.card.move(int(clamp_x(chosen_pos.x())), int(clamp_y(chosen_pos.y())))

    def _update_interactive_mask(self):
        """Carves a clickable hole over the highlighted widget while keeping card clickable."""
        bounds = self.rect()
        if bounds.isEmpty():
            self.clearMask()
            return
        if self._target_rect is None:
            self.clearMask()
            return

        region = QRegion(bounds)
        region = region.subtracted(QRegion(self._target_rect))
        if self.card.isVisible() or not self.card.geometry().isEmpty():
            region = region.united(QRegion(self.card.geometry()))
        self.setMask(region)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        full_rect = QRectF(self.rect())
        path = QPainterPath()
        path.addRect(full_rect)

        if self._target_rect is not None:
            pad = self._HIGHLIGHT_PADDING
            safe_bounds = full_rect.adjusted(3, 3, -3, -3)
            padded = QRectF(self._target_rect.adjusted(-pad, -pad, pad, pad)).intersected(
                safe_bounds
            )
            hole = QPainterPath()
            hole.addRoundedRect(padded, 10, 10)
            dim_path = path.subtracted(hole)
            painter.fillPath(dim_path, QColor(19, 18, 36, 175))

            outer_pen = QPen(QColor(160, 120, 255, 60), 6.0)
            painter.setPen(outer_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(
                padded.adjusted(-2, -2, 2, 2).intersected(full_rect.adjusted(1, 1, -1, -1)),
                12,
                12,
            )

            inner_pen = QPen(QColor(139, 92, 246, 230), 2.5)
            painter.setPen(inner_pen)
            painter.drawRoundedRect(padded, 10, 10)
        else:
            painter.fillPath(path, QColor(19, 18, 36, 150))

        painter.end()

    def next_step(self):
        if self.current_index < len(self.steps) - 1:
            self.current_index += 1
            self.update_step_display()
        else:
            self.finish_tutorial()

    def prev_step(self):
        if self.current_index > 0:
            self.current_index -= 1
            self.update_step_display()

    def finish_tutorial(self):
        """Marks the tutorial completed and closes the overlay."""
        if self._is_tearing_down:
            return
        if self.page_key:
            self.tutorial_manager.mark_completed(self.page_key)
        self.tutorial_completed.emit()
        self._teardown()

    def skip_tutorial(self):
        """Marks the tutorial dismissed and closes the overlay immediately."""
        if self._is_tearing_down:
            return
        if self.page_key:
            self.tutorial_manager.mark_dismissed(self.page_key)
        self.tutorial_dismissed.emit()
        self._teardown()

    def close_without_recording(self):
        """Closes overlay cleanly on page switch/lock/exit without altering tutorial state."""
        if not self._is_tearing_down:
            self._teardown()

    def _teardown(self):
        self._is_tearing_down = True
        self._recalc_timer.stop()
        self._clear_target_watchers()
        for widget in list(self._watched_widgets):
            try:
                widget.removeEventFilter(self)
            except RuntimeError:
                pass
        self._watched_widgets.clear()
        self.clearMask()
        self.hide()
        self.deleteLater()
