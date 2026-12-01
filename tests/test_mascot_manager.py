"""Unit tests for MascotManager and mascot asset fidelity."""

import os
import pytest
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QApplication

from mascot_manager import MascotManager
from ui.widgets.mascot_widget import MascotEmptyState, MascotWidget


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_mascot_manager_singleton(qapp):
    m1 = MascotManager.get_instance()
    m2 = MascotManager.get_instance()
    assert m1 is m2


def test_mascot_resolution_and_transparency(qapp):
    mm = MascotManager.get_instance()
    roles = [
        MascotManager.PASSWORDS,
        MascotManager.PHOTOS,
        MascotManager.CONTACTS,
        MascotManager.PROFESSOR,
    ]

    for role in roles:
        path = mm.get_path(role)
        assert path is not None, f"Path not found for role {role}"
        assert path.is_file(), f"File does not exist: {path}"

        image = mm.get_image(role)
        assert image is not None, f"Failed to load QImage for {role}"
        assert not image.isNull()
        # Must have alpha channel preserved
        assert image.hasAlphaChannel(), f"{role} does not have alpha channel"
        assert image.width() == 2048
        assert image.height() == 2048


def test_mascot_scaling_and_aspect_ratio(qapp):
    mm = MascotManager.get_instance()
    # Square scaling
    pixmap = mm.get_pixmap(MascotManager.PROFESSOR, width=64, height=64)
    assert pixmap is not None
    assert pixmap.width() == 64
    assert pixmap.height() == 64

    # Keep aspect ratio test
    pixmap_rect = mm.get_pixmap(MascotManager.PROFESSOR, width=128, height=64, keep_aspect_ratio=True)
    assert pixmap_rect is not None
    assert pixmap_rect.width() == 64
    assert pixmap_rect.height() == 64


def test_mascot_page_distribution(qapp):
    mm = MascotManager.get_instance()

    # Cofre de Senhas -> Senhas e dados
    vault_pix = mm.get_mascot_for_page("vault", width=48, height=48)
    assert vault_pix is not None

    # Gerador de Senhas -> Senhas e dados
    pwd_pix = mm.get_mascot_for_page("password", width=48, height=48)
    assert pwd_pix is not None

    # Fotos e Mídias -> Fotos
    img_pix = mm.get_mascot_for_page("images", width=48, height=48)
    assert img_pix is not None

    # Catálogo Telefônico -> Lista telefônica
    contacts_pix = mm.get_mascot_for_page("contacts", width=48, height=48)
    assert contacts_pix is not None

    # Segurança, Configurações, Sobre -> MUST return None (no invented mascot)
    assert mm.get_mascot_for_page("security") is None
    assert mm.get_mascot_for_page("settings") is None
    assert mm.get_mascot_for_page("about") is None


def test_tutorial_mascot_is_professor(qapp):
    mm = MascotManager.get_instance()
    tut_pix = mm.get_tutorial_mascot(width=60, height=60)
    assert tut_pix is not None
    assert tut_pix.width() == 60
    assert tut_pix.height() == 60


def test_mascot_widget_rendering(qapp):
    widget = MascotWidget("passwords", size=48)
    assert widget.width() == 48
    assert widget.height() == 48

    widget.set_mascot_size(64, 64)
    assert widget.width() == 64
    assert widget.height() == 64

    widget.set_mascot("photos")
    assert widget._mascot_key == "photos"


def test_mascot_empty_state_widget(qapp):
    empty = MascotEmptyState(
        "passwords",
        title="Cofre Vazio",
        description="Nenhuma conta cadastrada.",
        mascot_size=80,
    )
    assert empty.title_label.text() == "Cofre Vazio"
    assert empty.description_label.text() == "Nenhuma conta cadastrada."

    empty.setText("Novo texto de ajuda.")
    assert empty.description_label.text() == "Novo texto de ajuda."
