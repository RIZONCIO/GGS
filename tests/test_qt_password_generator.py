import inspect
import math
import string

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QInputDialog, QLineEdit

from ui.qt import password_engine
from ui.qt.password_generator_page import PasswordGeneratorPage


class MemoryConfig:
    def __init__(self, values=None):
        self.values = {
            "mask_passwords_by_default": True,
            "auto_clear_clipboard_seconds": 30,
        }
        if values:
            self.values.update(values)

    def get(self, key, default=None):
        return self.values.get(key, default)


@pytest.fixture(scope="module")
def application():
    app = QApplication.instance() or QApplication([])
    yield app


def test_generator_uses_secrets_and_not_the_pseudorandom_module(monkeypatch):
    source = inspect.getsource(password_engine)
    assert "import secrets" in source
    assert "import random" not in source
    assert "random." not in source

    choices = []
    monkeypatch.setattr(
        password_engine.secrets,
        "choice",
        lambda pool: choices.append(pool) or pool[0],
    )
    password = password_engine.generate_password(
        12,
        keyword="key",
        uppercase=False,
        lowercase=False,
        numbers=True,
        symbols=False,
    )

    prefix, suffix = password.split("key")
    assert len(password) == 12
    assert prefix.isdigit()
    assert suffix.isdigit()
    assert len(choices) == 9
    assert all(pool == string.digits for pool in choices)


@pytest.mark.parametrize("length", [8, 20, 64, 128])
def test_generator_respects_selected_character_alphabets_and_length(length):
    password = password_engine.generate_password(
        length,
        uppercase=False,
        lowercase=False,
        numbers=True,
        symbols=False,
    )

    assert len(password) == length
    assert password.isdigit()


def test_custom_word_is_inserted_between_random_segments_and_has_no_entropy():
    password = password_engine.generate_password(
        32,
        keyword="PredictableWord",
        uppercase=False,
        lowercase=False,
        numbers=True,
        symbols=True,
    )
    prefix, suffix = password.split("PredictableWord")

    assert len(password) == 32
    assert prefix and suffix
    assert all(character.isdigit() or character in string.punctuation for character in prefix + suffix)
    expected = 17 * math.log2(len(string.digits + string.punctuation))
    entropy = password_engine.estimate_entropy(
        len(password),
        keyword_length=len("PredictableWord"),
        uppercase=False,
        lowercase=False,
        numbers=True,
        symbols=True,
    )
    assert entropy == pytest.approx(expected)


def test_length_word_and_empty_alphabet_validation():
    with pytest.raises(ValueError, match="entre 8 e 128"):
        password_engine.generate_password(7)
    with pytest.raises(ValueError, match="ao menos um conjunto"):
        password_engine.generate_password(
            20, uppercase=False, lowercase=False, numbers=False, symbols=False
        )
    with pytest.raises(ValueError, match="antes e depois"):
        password_engine.generate_password(8, keyword="too-long")


@pytest.mark.parametrize(
    ("entropy", "expected"),
    [(None, "Fraca"), (39.9, "Fraca"), (40, "Razoável"), (60, "Forte"), (80, "Muito Forte")],
)
def test_entropy_bands_have_explicit_thresholds(entropy, expected):
    assert password_engine.strength_label(entropy) == expected


def test_generator_page_defaults_to_20_characters_and_masks_password(application):
    page = PasswordGeneratorPage(MemoryConfig())

    assert page.length.value() == 20
    assert page.length_slider.maximum() >= 64
    assert page.password.echoMode() == QLineEdit.EchoMode.Password
    page.generate()
    assert len(page.password.text()) == 20
    assert page.current_length.text() == "Comprimento atual: 20 caracteres"
    assert "bits" in page.current_entropy.text()
    assert page.strength_label.text() == "Muito Forte"
    assert page.password.echoMode() == QLineEdit.EchoMode.Password
    page.clear_sensitive_data()


def test_generator_columns_adapt_to_window_width(application):
    page = PasswordGeneratorPage(MemoryConfig())

    page.show()
    page.resize(800, 700)
    application.processEvents()
    assert page.columns.orientation() == Qt.Orientation.Vertical

    page.resize(1200, 800)
    application.processEvents()
    assert page.columns.orientation() == Qt.Orientation.Horizontal
    page.close()


def test_password_copy_and_keepass_save_use_identical_displayed_value(
    application, monkeypatch
):
    copied = []
    saved = []

    class UnlockedVault:
        def is_database_locked(self):
            return False

        def add_entry(self, **entry):
            saved.append(entry)
            return True

    page = PasswordGeneratorPage(
        MemoryConfig(),
        keepass_manager=UnlockedVault(),
        copy_sensitive=copied.append,
    )
    exact_password = "Same-Displayed-Copied-And-Saved-Password-42!"
    monkeypatch.setattr(
        "ui.qt.password_generator_page.generate_password",
        lambda *_args, **_kwargs: exact_password,
    )
    page.generate()
    page.copy_password()
    monkeypatch.setattr(
        QInputDialog,
        "getText",
        lambda *_args, **_kwargs: ("Sample service", True),
    )
    page.save_to_vault()

    assert page.password.text() == exact_password
    assert copied == [exact_password]
    assert saved[0]["password"] == exact_password
    assert saved[0]["title"] == "Sample service"


def test_generator_reports_nist_guidance_without_certification_language(application):
    page = PasswordGeneratorPage(MemoryConfig())
    guidance = " ".join(
        label.text() for label in page.guidance_card.findChildren(type(page.strength_detail))
    )

    assert "15 caracteres" in guidance
    assert "64" in guidance
    assert "MFA" in guidance
    assert "não define essas faixas" in guidance
    assert "certifica esta avaliação" in guidance
    page.close()
