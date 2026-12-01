"""FortiCore Qt password generator and NIST-aligned guidance."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QProgressBar,
    QScrollArea,
    QSlider,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
    QInputDialog,
)

from ui.assets.icons import phosphor_icon
from ui.qt.password_engine import (
    MAX_PASSWORD_LENGTH,
    MIN_PASSWORD_LENGTH,
    estimate_entropy,
    generate_password,
    strength_label,
)
from ui.theme.tokens import COLORS
from ui.widgets import AnimatedButton, MascotWidget, StatusIndicator

NIST_PASSWORD_GUIDANCE_URL = (
    "https://pages.nist.gov/800-63-4/sp800-63b/authenticators/#password"
)


class PasswordGeneratorPage(QWidget):
    """Generate passwords locally and save the exact visible value to KeePass."""

    def __init__(
        self,
        config_manager,
        notify_action=None,
        parent=None,
        keepass_manager=None,
        copy_sensitive=None,
    ):
        super().__init__(parent)
        self.config_manager = config_manager
        self.notify_action = notify_action
        self.keepass_manager = keepass_manager
        self.copy_sensitive = copy_sensitive
        self._owned_clipboard_text = None
        self._clipboard_timer = QTimer(self)
        self._clipboard_timer.setSingleShot(True)
        self._clipboard_timer.timeout.connect(self._clear_owned_clipboard)
        self._build_ui()
        self._update_save_availability()

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(5, 5, 5, 5)

        self.scroll = QScrollArea()
        self.scroll.setObjectName("passwordGeneratorScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.viewport().setObjectName("passwordGeneratorViewport")
        content = QWidget()
        content.setObjectName("passwordGeneratorContent")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(10, 8, 10, 12)
        content_layout.setSpacing(12)

        heading_row = QHBoxLayout()
        heading_row.setSpacing(12)
        self.mascot_badge = MascotWidget("passwords", size=48, parent=content)
        heading_row.addWidget(self.mascot_badge)
        heading = QLabel("Gerador de Senhas Seguras")
        heading.setObjectName("pageTitle")
        heading_row.addWidget(heading)
        heading_row.addStretch(1)
        generation_status = StatusIndicator("Geração local · sem consultas externas", True)
        generation_status.setMinimumWidth(280)
        heading_row.addWidget(generation_status)
        content_layout.addLayout(heading_row)

        body = QHBoxLayout()
        body.setSpacing(12)
        self.category_panel = QFrame()
        self.category_panel.setObjectName("categoryPanel")
        self.category_panel.setFixedWidth(184)
        category_layout = QVBoxLayout(self.category_panel)
        category_layout.setContentsMargins(10, 12, 10, 10)
        category_header = QLabel("NAVEGAÇÃO")
        category_header.setObjectName("fieldLabel")
        category_layout.addWidget(category_header)
        self.category_list = QListWidget()
        self.category_list.setAccessibleName("Seções do gerador")
        for label, target in (
            ("Nova senha", "resultCard"),
            ("Personalizar", "optionsCard"),
            ("Orientações", "guidanceCard"),
        ):
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, target)
            self.category_list.addItem(item)
        self.category_list.setCurrentRow(0)
        self.category_list.currentItemChanged.connect(self._navigate_category)
        category_layout.addWidget(self.category_list, 1)

        privacy = QLabel("A senha é gerada neste dispositivo. Ela nunca é enviada ao HIBP.")
        privacy.setObjectName("mutedText")
        privacy.setWordWrap(True)
        category_layout.addWidget(privacy)
        body.addWidget(self.category_panel)

        self.columns = QSplitter(Qt.Orientation.Horizontal)
        self.columns.setChildrenCollapsible(False)
        self.generator_column = QWidget()
        generator_layout = QVBoxLayout(self.generator_column)
        generator_layout.setContentsMargins(0, 0, 0, 0)
        generator_layout.setSpacing(12)

        self.result_card = QFrame()
        self.result_card.setObjectName("panelCard")
        result_layout = QVBoxLayout(self.result_card)
        result_layout.setContentsMargins(16, 14, 16, 14)
        result_heading = QHBoxLayout()
        result_title = QLabel("SUA NOVA SENHA")
        result_title.setObjectName("fieldLabel")
        result_heading.addWidget(result_title)
        result_heading.addStretch(1)
        mask_password = self.config_manager.get("mask_passwords_by_default", True)
        self.toggle_visibility = AnimatedButton(
            "Mostrar" if mask_password else "Ocultar"
        )
        self.toggle_visibility.setIcon(
            phosphor_icon("eye" if mask_password else "eye-slash", COLORS["muted"])
        )
        self.toggle_visibility.setAccessibleName("Mostrar ou ocultar senha")
        self.toggle_visibility.clicked.connect(self._toggle_visibility)
        result_heading.addWidget(self.toggle_visibility)
        self.generate_button = AnimatedButton("Gerar novamente")
        self.generate_button.setObjectName("primaryButton")
        self.generate_button.setIcon(phosphor_icon("arrows-clockwise", COLORS["white"]))
        self.generate_button.clicked.connect(self.generate)
        result_heading.addWidget(self.generate_button)
        result_layout.addLayout(result_heading)

        password_row = QHBoxLayout()
        self.password = QLineEdit()
        self.password.setObjectName("monoValue")
        self.password.setAccessibleName("Senha gerada")
        self.password.setReadOnly(True)
        self.password.setPlaceholderText("Gere uma senha para exibi-la aqui")
        self.password.setEchoMode(
            QLineEdit.EchoMode.Password
            if self.config_manager.get("mask_passwords_by_default", True)
            else QLineEdit.EchoMode.Normal
        )
        self.password.setMinimumHeight(44)
        password_row.addWidget(self.password, 1)
        self.copy_button = AnimatedButton("Copiar")
        self.copy_button.setIcon(phosphor_icon("copy", COLORS["primary"]))
        self.copy_button.clicked.connect(self.copy_password)
        password_row.addWidget(self.copy_button)
        result_layout.addLayout(password_row)

        quality_row = QHBoxLayout()
        self.strength_heading = QLabel("Qualidade estimada")
        self.strength_heading.setObjectName("mutedText")
        quality_row.addWidget(self.strength_heading)
        quality_row.addStretch(1)
        self.strength_label = QLabel("Aguardando senha")
        self.strength_label.setObjectName("sectionTitle")
        quality_row.addWidget(self.strength_label)
        result_layout.addLayout(quality_row)
        self.strength_progress = QProgressBar()
        self.strength_progress.setRange(0, 4)
        self.strength_progress.setValue(0)
        self.strength_progress.setTextVisible(False)
        self.strength_progress.setAccessibleName(
            "Faixa heurística de entropia; não é uma porcentagem de proteção"
        )
        result_layout.addWidget(self.strength_progress)
        self.strength_detail = QLabel(
            "Entropia teórica calculada apenas a partir dos caracteres aleatórios."
        )
        self.strength_detail.setObjectName("mutedText")
        self.strength_detail.setWordWrap(True)
        result_layout.addWidget(self.strength_detail)
        generator_layout.addWidget(self.result_card)

        self.options_card = QFrame()
        self.options_card.setObjectName("panelCard")
        options_layout = QVBoxLayout(self.options_card)
        options_layout.setContentsMargins(16, 14, 16, 14)
        options_title = QLabel("Personalizar Senha")
        options_title.setObjectName("sectionTitle")
        options_layout.addWidget(options_title)

        length_header = QHBoxLayout()
        length_header.addWidget(QLabel("Tamanho da senha"))
        length_header.addStretch(1)
        self.length = QSpinBox()
        self.length.setRange(MIN_PASSWORD_LENGTH, MAX_PASSWORD_LENGTH)
        self.length.setValue(20)
        self.length.setSuffix(" caracteres")
        self.length.setAccessibleName("Comprimento da senha")
        length_header.addWidget(self.length)
        options_layout.addLayout(length_header)
        self.length_slider = QSlider(Qt.Orientation.Horizontal)
        self.length_slider.setRange(MIN_PASSWORD_LENGTH, MAX_PASSWORD_LENGTH)
        self.length_slider.setValue(20)
        self.length_slider.setAccessibleName("Ajustar comprimento da senha")
        self.length_slider.valueChanged.connect(self.length.setValue)
        self.length.valueChanged.connect(self.length_slider.setValue)
        options_layout.addWidget(self.length_slider)
        length_ticks = QHBoxLayout()
        length_ticks.addWidget(QLabel("8"))
        length_ticks.addStretch(1)
        recommended = QLabel("20 · recomendado")
        recommended.setObjectName("mutedText")
        length_ticks.addWidget(recommended)
        length_ticks.addStretch(1)
        length_ticks.addWidget(QLabel(str(MAX_PASSWORD_LENGTH)))
        options_layout.addLayout(length_ticks)

        self.keyword = QLineEdit()
        self.keyword.setPlaceholderText("Opcional — palavra inserida entre trechos aleatórios")
        self.keyword.setAccessibleName("Palavra personalizada opcional")
        keyword_label = QLabel("Palavra personalizada")
        keyword_label.setObjectName("fieldLabel")
        options_layout.addWidget(keyword_label)
        options_layout.addWidget(self.keyword)
        keyword_note = QLabel(
            "A palavra é previsível e não acrescenta entropia; são gerados caracteres "
            "aleatórios antes e depois dela."
        )
        keyword_note.setObjectName("mutedText")
        keyword_note.setWordWrap(True)
        options_layout.addWidget(keyword_note)

        self.character_options = []
        character_grid = QHBoxLayout()
        left_options = QVBoxLayout()
        right_options = QVBoxLayout()
        for index, (label, key) in enumerate(
            (
                ("Letras maiúsculas · A–Z", "uppercase"),
                ("Letras minúsculas · a–z", "lowercase"),
                ("Números · 0–9", "numbers"),
                ("Símbolos · !@#$…", "symbols"),
            )
        ):
            checkbox = QCheckBox(label)
            checkbox.setChecked(True)
            checkbox.setAccessibleName(label)
            checkbox.setProperty("characterSet", key)
            self.character_options.append(checkbox)
            (left_options if index % 2 == 0 else right_options).addWidget(checkbox)
        character_grid.addLayout(left_options)
        character_grid.addLayout(right_options)
        options_layout.addLayout(character_grid)

        self.save_button = AnimatedButton("Salvar esta senha no cofre")
        self.save_button.setObjectName("primaryButton")
        self.save_button.setIcon(phosphor_icon("bookmark-simple", COLORS["white"]))
        self.save_button.clicked.connect(self.save_to_vault)
        options_layout.addWidget(self.save_button)
        self.message = QLabel("")
        self.message.setObjectName("mutedText")
        self.message.setWordWrap(True)
        options_layout.addWidget(self.message)
        generator_layout.addWidget(self.options_card)

        self.guidance_card = QFrame()
        self.guidance_card.setObjectName("panelCard")
        guidance_layout = QVBoxLayout(self.guidance_card)
        guidance_layout.setContentsMargins(16, 14, 16, 14)
        guidance_title = QLabel("Orientações de Segurança")
        guidance_title.setObjectName("sectionTitle")
        guidance_layout.addWidget(guidance_title)

        metrics = QFrame()
        metrics.setObjectName("heroCard")
        metrics_layout = QVBoxLayout(metrics)
        metrics_layout.setContentsMargins(12, 10, 12, 10)
        self.current_length = QLabel("Comprimento atual: —")
        self.current_length.setObjectName("monoValue")
        self.current_entropy = QLabel("Entropia estimada: disponível após gerar")
        self.current_entropy.setObjectName("monoValue")
        metrics_layout.addWidget(self.current_length)
        metrics_layout.addWidget(self.current_entropy)
        guidance_layout.addWidget(metrics)

        guidance_layout.addWidget(
            self._guidance_item(
                "Comprimento",
                "O NIST SP 800-63B-4 estabelece mínimo de 15 caracteres para senha "
                "usada sozinha; permite mínimo de 8 quando usada apenas com MFA e "
                "recomenda aceitar pelo menos 64. O padrão do gerador é 20.",
            )
        )
        guidance_layout.addWidget(
            self._guidance_item(
                "Senhas únicas",
                "Use uma senha diferente para cada conta. Se um serviço for exposto, "
                "a reutilização não deve comprometer suas outras contas.",
            )
        )
        guidance_layout.addWidget(
            self._guidance_item(
                "Opções de caracteres",
                "Os conjuntos selecionados definem o alfabeto disponível para geração; "
                "não são regras obrigatórias de composição.",
            )
        )
        guidance_layout.addWidget(
            self._guidance_item(
                "Autenticação multifator",
                "Ative MFA quando o serviço oferecer esse recurso. Senhas, mesmo longas, "
                "não são resistentes a phishing por si só.",
            )
        )
        self.entropy_explanation = QLabel(
            "Categorias heurísticas do gerador: Fraca < 40 bits; Razoável 40–<60; "
            "Forte 60–<80; Muito Forte ≥ 80. Bits estimados somente para a parte "
            "aleatória, supondo escolha uniforme. O NIST não define essas faixas nem "
            "certifica esta avaliação; elas não medem proteção contra phishing, "
            "malware ou reutilização."
        )
        self.entropy_explanation.setObjectName("mutedText")
        self.entropy_explanation.setWordWrap(True)
        guidance_layout.addWidget(self.entropy_explanation)

        nist_link = QPushButton("Fonte: NIST SP 800-63B-4 · Senhas")
        nist_link.setAccessibleName("Abrir orientação oficial NIST sobre senhas")
        nist_link.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(NIST_PASSWORD_GUIDANCE_URL))
        )
        guidance_layout.addWidget(nist_link)
        guidance_layout.addStretch(1)

        self.columns.addWidget(self.generator_column)
        self.columns.addWidget(self.guidance_card)
        self.columns.setStretchFactor(0, 3)
        self.columns.setStretchFactor(1, 2)
        self.columns.setSizes([620, 430])
        body.addWidget(self.columns, 1)
        content_layout.addLayout(body, 1)
        self.scroll.setWidget(content)
        outer.addWidget(self.scroll, 1)

    @staticmethod
    def _guidance_item(title: str, detail: str) -> QWidget:
        card = QFrame()
        card.setObjectName("heroCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 9, 12, 9)
        heading = QLabel(title)
        heading.setObjectName("sectionTitle")
        description = QLabel(detail)
        description.setObjectName("mutedText")
        description.setWordWrap(True)
        layout.addWidget(heading)
        layout.addWidget(description)
        return card

    def _navigate_category(self, current, _previous):
        if current is None:
            return
        target = {
            "resultCard": self.result_card,
            "optionsCard": self.options_card,
            "guidanceCard": self.guidance_card,
        }.get(current.data(Qt.ItemDataRole.UserRole))
        if target is not None:
            self.scroll.ensureWidgetVisible(target, 10, 10)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.columns.setOrientation(
            Qt.Orientation.Horizontal
            if self.width() >= 1080
            else Qt.Orientation.Vertical
        )

    def _selected_options(self):
        return {
            option.property("characterSet"): option.isChecked()
            for option in self.character_options
        }

    def generate(self):
        options = self._selected_options()
        try:
            generated = generate_password(
                self.length.value(),
                keyword=self.keyword.text(),
                **options,
            )
            entropy = estimate_entropy(
                len(generated),
                keyword_length=len(self.keyword.text()),
                **options,
            )
        except ValueError as error:
            self.message.setText(str(error))
            return

        self.password.setText(generated)
        self.current_length.setText(
            f"Comprimento atual: {len(generated)} caracteres"
        )
        self._update_strength(entropy)
        self.message.setText("Senha gerada localmente. Nenhuma consulta externa foi feita.")
        self._update_save_availability()
        if self.notify_action is not None:
            self.notify_action("Senha gerada localmente.", "password_generated")

    def _update_strength(self, entropy):
        label = strength_label(entropy)
        level = {"Fraca": 1, "Razoável": 2, "Forte": 3, "Muito Forte": 4}[label]
        self.strength_label.setText(label)
        self.strength_progress.setValue(level)
        self.current_entropy.setText(
            f"Entropia estimada: {entropy:.1f} bits · somente parte aleatória"
            if entropy is not None
            else "Entropia estimada: indisponível"
        )
        self.strength_detail.setText(
            "Estimativa teórica da parte aleatória; a palavra personalizada não "
            "contribui para os bits calculados."
        )

    def _toggle_visibility(self):
        visible = self.password.echoMode() == QLineEdit.EchoMode.Password
        self.password.setEchoMode(
            QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
        )
        self.toggle_visibility.setText("Ocultar" if visible else "Mostrar")
        self.toggle_visibility.setIcon(
            phosphor_icon("eye-slash" if visible else "eye", COLORS["muted"])
        )

    def copy_password(self):
        value = self.password.text()
        if not value:
            self.message.setText("Gere uma senha antes de copiar.")
            return
        if self.copy_sensitive is not None:
            self.copy_sensitive(value)
        else:
            clipboard = QApplication.clipboard()
            clipboard.setText(value)
            self._owned_clipboard_text = value
            timeout = self.config_manager.get("auto_clear_clipboard_seconds", 30)
            self._clipboard_timer.stop()
            if timeout:
                self._clipboard_timer.start(timeout * 1000)
        self.message.setText("Senha copiada; a limpeza automática segue suas configurações.")

    def _clear_owned_clipboard(self):
        if self._owned_clipboard_text is None:
            return
        clipboard = QApplication.clipboard()
        if clipboard.text() == self._owned_clipboard_text:
            clipboard.clear()
        self._owned_clipboard_text = None

    def _update_save_availability(self):
        available = bool(
            self.keepass_manager is not None
            and not self.keepass_manager.is_database_locked()
        )
        self.save_button.setEnabled(available and bool(self.password.text()))
        if self.keepass_manager is None:
            self.save_button.setToolTip("O cofre KeePass não está disponível nesta página.")
        elif not available:
            self.save_button.setToolTip("Desbloqueie o cofre KeePass para salvar a senha.")
        else:
            self.save_button.setToolTip("Salva exatamente a senha exibida no cofre KeePass.")

    def refresh_state(self):
        self._update_save_availability()

    def save_to_vault(self):
        self._update_save_availability()
        password = self.password.text()
        if not password or self.keepass_manager is None:
            self.message.setText("Gere uma senha e desbloqueie o KeePass antes de salvar.")
            return
        if self.keepass_manager.is_database_locked():
            self.message.setText("Desbloqueie o cofre KeePass antes de salvar.")
            return
        title, accepted = QInputDialog.getText(
            self,
            "Salvar no cofre KeePass",
            "Nome da conta ou serviço:",
        )
        if not accepted:
            return
        title = title.strip()
        if not title:
            self.message.setText("Informe um nome para identificar a entrada.")
            return
        saved = self.keepass_manager.add_entry(
            title=title,
            username="",
            password=password,
            url="",
            notes="Senha gerada localmente pelo FortiCore Sentinel.",
            custom_properties={"entry_type": "login"},
        )
        if not saved:
            self.message.setText(
                "Não foi possível salvar a entrada. Verifique o estado do cofre."
            )
            return
        self.message.setText("Senha salva no KeePass; o valor exibido foi preservado.")
        if self.notify_action is not None:
            self.notify_action("Senha salva no cofre KeePass.", "entry_saved")

    def clear_sensitive_data(self):
        self._clipboard_timer.stop()
        self._clear_owned_clipboard()
        self.password.clear()
        self.keyword.clear()
        self.current_length.setText("Comprimento atual: —")
        self.current_entropy.setText("Entropia estimada: disponível após gerar")
        self.strength_label.setText("Aguardando senha")
        self.strength_progress.setValue(0)
        self.strength_detail.setText(
            "Entropia teórica calculada apenas a partir dos caracteres aleatórios."
        )
        self._update_save_availability()
