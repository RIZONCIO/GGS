import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QPushButton

from utils.translations import (
    translate_text,
    translate_widget_tree,
)


class Config:
    def __init__(self, language):
        self.language = language

    def get(self, key, default=None):
        if key == "language":
            return self.language
        return default


def test_translation_catalog_changes_core_visible_text():
    assert translate_text(Config("en"), "Configurações") == "Settings"
    assert translate_text(Config("pt-PT"), "Senhas") == "Palavras-passe"
    assert translate_text(Config("es"), "Novo contato") == "Nuevo contacto"
    assert translate_text(Config("ru"), "Excluir") == "Удалить"


def test_widget_tree_translation_reaches_labels_buttons_and_placeholders():
    app = QApplication.instance() or QApplication([])
    root = QLabel("Configurações")
    root.setObjectName("root")
    button = QPushButton("Excluir", root)
    entry = QLineEdit(root)
    entry.setPlaceholderText("Pesquisar nome")

    translate_widget_tree(root, Config("en"))

    assert root.text() == "Settings"
    assert button.text() == "Delete"
    assert entry.placeholderText() == "Search name"


def test_live_language_switch_is_reversible():
    en = Config("en")
    pt_br = Config("pt-BR")
    es = Config("es")

    english = translate_text(en, "Excluir")
    assert english == "Delete"
    assert translate_text(es, english) == "Eliminar"
    assert translate_text(pt_br, "Eliminar") == "Excluir"
