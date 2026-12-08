"""Compact About page for the FortiCore Qt interface."""

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ui.assets.icons import phosphor_icon
from ui.theme.tokens import COLORS


FORTICORE_VERSION = "1.0 Beta"
FORTICORE_GITHUB = "https://github.com/RIZONCIO/GGS"
FORTICORE_OFFICIAL_SITE = None


class AboutPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        heading = QLabel("Sobre")
        heading.setObjectName("pageTitle")
        layout.addWidget(heading)

        card = QFrame()
        card.setObjectName("panelCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(18, 16, 18, 16)
        card_layout.setSpacing(10)

        name = QLabel("FortiCore")
        name.setObjectName("sectionTitle")
        card_layout.addWidget(name)
        card_layout.addWidget(
            QLabel(
                "Aplicativo local para gerenciamento seguro de senhas, cofres "
                "KeePass e dados pessoais, com recursos de privacidade e segurança."
            )
        )

        grid = QGridLayout()
        grid.setColumnStretch(1, 1)
        grid.addWidget(QLabel("Versão instalada:"), 0, 0)
        grid.addWidget(QLabel(FORTICORE_VERSION), 0, 1)
        grid.addWidget(QLabel("Responsáveis:"), 1, 0)
        grid.addWidget(
            QLabel("Identificação oficial ainda não configurada."),
            1,
            1,
        )
        grid.addWidget(QLabel("Licença:"), 2, 0)
        grid.addWidget(QLabel("MIT"), 2, 1)
        card_layout.addLayout(grid)

        links = QHBoxLayout()
        github = QPushButton("Abrir repositório no GitHub")
        github.setIcon(phosphor_icon("github-logo", COLORS["primary"]))
        github.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(FORTICORE_GITHUB))
        )
        links.addWidget(github)

        site = QPushButton("Site oficial — disponível futuramente")
        site.setIcon(phosphor_icon("globe", COLORS["muted"]))
        site.setEnabled(bool(FORTICORE_OFFICIAL_SITE))
        if FORTICORE_OFFICIAL_SITE:
            site.clicked.connect(
                lambda: QDesktopServices.openUrl(QUrl(FORTICORE_OFFICIAL_SITE))
            )
        links.addWidget(site)
        links.addStretch(1)
        card_layout.addLayout(links)
        layout.addWidget(card)
        layout.addStretch(1)
