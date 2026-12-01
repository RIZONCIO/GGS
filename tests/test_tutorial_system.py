"""Unit and integration tests for FortiCore Sentinel's tutorial system."""

import os
import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget

from tutorial_content import TUTORIAL_DEFINITIONS, TutorialStep, get_tutorial_for_page
from tutorial_manager import TutorialManager
from tutorial_overlay import TutorialCard, TutorialOverlay
from utils.config_manager import ConfigManager


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


class _MemoryConfig:
    def __init__(self):
        self._data = {}

    def get(self, key, default=None):
        return self._data.get(key, default)

    def set(self, key, value):
        self._data[key] = value


def test_tutorial_content_definitions():
    for page_key in ("vault", "password", "images", "contacts"):
        steps = get_tutorial_for_page(page_key)
        assert len(steps) >= 4, f"Page {page_key} should have at least 4 tutorial steps"

        # Intro step must use category mascot
        intro_step = steps[0]
        assert intro_step.mascot_key in ("passwords", "photos", "contacts")

        # Subsequent steps use professor for guidance
        has_professor = any(s.mascot_key == "professor" for s in steps)
        assert has_professor, f"Page {page_key} should feature Professor mascot in guidance steps"

        for step in steps:
            assert step.step_id
            assert step.title
            assert step.content
            assert len(step.content) > 10


def test_tutorial_manager_lifecycle():
    cfg = _MemoryConfig()
    tm = TutorialManager(config_manager=cfg)

    # Initial state
    assert tm.is_enabled()
    assert tm.should_show_tutorial("vault")
    assert tm.should_show_tutorial("contacts")
    assert not tm.is_completed("vault")
    assert not tm.is_dismissed("vault")

    # Complete vault
    tm.mark_completed("vault")
    assert tm.is_completed("vault")
    assert not tm.is_dismissed("vault")
    assert not tm.should_show_tutorial("vault")

    # Other pages remain unvisited
    assert tm.should_show_tutorial("contacts")
    assert tm.should_show_tutorial("images")

    # Dismiss contacts
    tm.mark_dismissed("contacts")
    assert tm.is_dismissed("contacts")
    assert not tm.is_completed("contacts")
    assert not tm.should_show_tutorial("contacts")

    # Reset single page
    tm.reset_page("contacts")
    assert not tm.is_dismissed("contacts")
    assert tm.should_show_tutorial("contacts")
    # Vault remains completed
    assert tm.is_completed("vault")

    # Reset all
    tm.reset_all()
    assert tm.should_show_tutorial("vault")
    assert tm.should_show_tutorial("contacts")
    assert not tm.is_completed("vault")

    # Disabling tutorials suppresses showing
    tm.set_enabled(False)
    assert not tm.is_enabled()
    assert not tm.should_show_tutorial("vault")


def test_tutorial_card_navigation(qapp):
    card = TutorialCard()
    card.show()
    steps = [
        TutorialStep("s1", "Etapa 1", "Conteúdo 1", mascot_key="passwords"),
        TutorialStep("s2", "Etapa 2", "Conteúdo 2", mascot_key="professor"),
    ]

    card.set_step(steps[0], current_index=0, total_steps=2)
    assert card.title_label.text() == "Etapa 1"
    assert card.progress_label.text() == "Passo 1 de 2"
    assert card.prev_button.isHidden()
    assert card.next_button.text() == "Próximo"

    card.set_step(steps[1], current_index=1, total_steps=2)
    assert card.title_label.text() == "Etapa 2"
    assert card.progress_label.text() == "Passo 2 de 2"
    assert not card.prev_button.isHidden()
    assert card.next_button.text() == "Concluir"


def test_tutorial_overlay_flow(qapp):
    cfg = _MemoryConfig()
    tm = TutorialManager(config_manager=cfg)

    # Build dummy page
    page = QWidget()
    page.resize(800, 600)
    layout = QVBoxLayout(page)
    button1 = QPushButton("Nova Senha")
    button2 = QPushButton("Backup")
    layout.addWidget(button1)
    layout.addWidget(button2)
    page.add_button = button1
    page.backup_button = button2
    page.show()

    steps = [
        TutorialStep("step_add", "Adicionar", "Texto adicionar", target_attr="add_button", mascot_key="passwords"),
        TutorialStep("step_backup", "Backup", "Texto backup", target_attr="backup_button", mascot_key="professor"),
    ]

    overlay = TutorialOverlay(page, steps, page_key="vault", tutorial_manager=tm, parent=page)
    overlay.show()

    # Step 0
    assert overlay.current_index == 0
    assert overlay._target_widget is button1
    assert overlay._target_rect is not None

    # Advance
    overlay.next_step()
    assert overlay.current_index == 1
    assert overlay._target_widget is button2

    # Go back
    overlay.prev_step()
    assert overlay.current_index == 0
    assert overlay._target_widget is button1

    # Advance and finish
    overlay.next_step()
    overlay.next_step()  # Last step triggers finish
    assert tm.is_completed("vault")


def test_tutorial_overlay_skip(qapp):
    cfg = _MemoryConfig()
    tm = TutorialManager(config_manager=cfg)

    page = QWidget()
    page.resize(800, 600)
    steps = [TutorialStep("step_1", "Intro", "Texto intro", mascot_key="passwords")]

    overlay = TutorialOverlay(page, steps, page_key="contacts", tutorial_manager=tm, parent=page)
    overlay.skip_tutorial()
    assert tm.is_dismissed("contacts")
    assert not tm.is_completed("contacts")


def test_tutorial_overlay_keyboard_shortcuts(qapp):
    cfg = _MemoryConfig()
    tm = TutorialManager(config_manager=cfg)

    page = QWidget()
    page.resize(800, 600)
    steps = [
        TutorialStep("s1", "P1", "C1"),
        TutorialStep("s2", "P2", "C2"),
    ]

    overlay = TutorialOverlay(page, steps, page_key="password", tutorial_manager=tm, parent=page)

    # Key Right advances
    event_right = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Right, Qt.KeyboardModifier.NoModifier)
    overlay.keyPressEvent(event_right)
    assert overlay.current_index == 1

    # Key Left goes back
    event_left = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Left, Qt.KeyboardModifier.NoModifier)
    overlay.keyPressEvent(event_left)
    assert overlay.current_index == 0

    # Key Escape dismisses
    event_esc = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
    overlay.keyPressEvent(event_esc)
    assert tm.is_dismissed("password")


def test_tutorial_fallback_for_missing_component(qapp):
    cfg = _MemoryConfig()
    tm = TutorialManager(config_manager=cfg)

    page = QWidget()
    page.resize(800, 600)
    # Refer to a non-existent attribute
    steps = [
        TutorialStep(
            "missing_step",
            "Elemento Ausente",
            "Orientação geral",
            target_attr="non_existent_widget",
            fallback_text="Explicação alternativa quando o botão não estiver na tela.",
        )
    ]

    # Must not raise an exception
    overlay = TutorialOverlay(page, steps, page_key="images", tutorial_manager=tm, parent=page)
    assert overlay._target_widget is None
    assert overlay._target_rect is None
    # Card is safely centered
    assert overlay.card.x() > 0
    assert overlay.card.y() > 0
