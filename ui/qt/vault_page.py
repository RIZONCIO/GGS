"""Qt dialogs and page for the existing KeePass-backed vault service."""

import io

from PySide6.QtCore import QSignalBlocker, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.authentication_service import AuthenticationService
from ui.assets.icons import phosphor_icon
from ui.theme.tokens import COLORS
from ui.widgets import AnimatedButton, MascotEmptyState, MascotWidget, StatusIndicator
from utils.translations import translate_widget_tree
from utils.url_handler import normalize_and_validate_url


ENTRY_CATEGORIES = {
    "login": "Login",
    "document": "Documento",
    "finance": "Finanças",
    "license": "Licença",
    "secure_note": "Nota segura",
}


class VaultAuthenticationDialog(QDialog):
    """Collects the existing master password and TOTP without creating a Tk root."""

    def __init__(
        self,
        authentication: AuthenticationService,
        parent=None,
        notify_error=None,
        config_manager=None,
    ):
        super().__init__(parent)
        self.authentication = authentication
        self.notify_error = notify_error
        self.config_manager = config_manager
        self.password = None
        self.first_setup = authentication.is_first_setup()
        self.setWindowTitle("Autenticação — FortiCore Sentinel")
        self.setMinimumWidth(440)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("🔐  Cofre KeePass"))
        form = QFormLayout()
        self.vault_name = QLineEdit()
        self.password_entry = QLineEdit()
        self.password_entry.setEchoMode(QLineEdit.EchoMode.Password)
        self.code_entry = QLineEdit()
        self.code_entry.setMaxLength(6)
        self.code_entry.setPlaceholderText("000000")
        form.addRow("Senha mestra:", self.password_entry)

        if self.first_setup:
            self.setWindowTitle("Configuração inicial — FortiCore Sentinel")
            self.vault_name.setText("FortiCore Sentinel")
            self.confirmation_entry = QLineEdit()
            self.confirmation_entry.setEchoMode(QLineEdit.EchoMode.Password)
            form.insertRow(0, "Nome do cofre:", self.vault_name)
            form.addRow("Confirmar senha:", self.confirmation_entry)
            secret = authentication.get_or_create_totp_secret()
            self._add_totp_setup(layout, secret)
        else:
            form.addRow("Código TOTP:", self.code_entry)
        layout.addLayout(form)
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        self.captcha_entry = QLineEdit()
        self.captcha_entry.setPlaceholderText("Resposta do CAPTCHA")
        self.captcha_label = QLabel()
        layout.addWidget(self.captcha_label)
        layout.addWidget(self.captcha_entry)
        self.recovery_entry = QLineEdit()
        self.recovery_entry.setPlaceholderText("Chave de recuperação")
        self.recovery_entry.setEchoMode(QLineEdit.EchoMode.Password)
        self.recovery_label = QLabel()
        layout.addWidget(self.recovery_label)
        layout.addWidget(self.recovery_entry)
        self.captcha_label.hide()
        self.captcha_entry.hide()
        self.recovery_label.hide()
        self.recovery_entry.hide()
        self.recovery_confirmation = QCheckBox("Salvei a chave de recuperação em local seguro")
        self.recovery_confirmation.hide()
        layout.addWidget(self.recovery_confirmation)
        self._refresh_security_status()
        layout.addWidget(QLabel("Os dados de autenticação são validados pelo serviço existente."))
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(
            "Configurar e desbloquear" if self.first_setup else "Desbloquear"
        )
        buttons.accepted.connect(self._authenticate)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.password_entry.setFocus()
        if self.config_manager is not None:
            translate_widget_tree(self, self.config_manager)

    def _add_totp_setup(self, layout, secret):
        import pyotp
        import qrcode

        name = self.vault_name.text().strip() or "FortiCore Sentinel"
        uri = pyotp.TOTP(secret).provisioning_uri(
            name=name, issuer_name="FortiCore Sentinel"
        )
        image = qrcode.make(uri)
        image_bytes = io.BytesIO()
        image.save(image_bytes, format="PNG")
        qr = QLabel()
        pixmap = QPixmap()
        pixmap.loadFromData(image_bytes.getvalue())
        qr.setPixmap(pixmap)
        qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(qr)
        layout.addWidget(QLabel(f"Escaneie o QR e informe o código: {secret}"))
        self.code_entry = QLineEdit()
        self.code_entry.setMaxLength(6)
        self.code_entry.setPlaceholderText("Código TOTP de 6 dígitos")
        layout.addWidget(self.code_entry)

    def _refresh_security_status(self):
        if getattr(self, "first_setup", True):
            return
        status = self.authentication.get_authentication_status()
        if status.fail_closed:
            text = "Autenticação bloqueada por segurança de integridade ou relógio."
        elif status.lock_remaining > 0:
            text = f"Bloqueio ativo. Tempo restante: {status.lock_remaining // 60:02d}:{status.lock_remaining % 60:02d}"
        elif status.recovery_required:
            text = "Recuperação obrigatória: informe a chave de recuperação salva separadamente."
        else:
            text = f"Tentativas restantes nesta etapa: {status.remaining_attempts}"
            if status.consecutive_failures >= 3:
                text += " · CAPTCHA obrigatório"
        self.status_label.setText(text)
        if status.captcha_required:
            question = self.authentication.ensure_captcha()
            if question:
                self.captcha_label.setText(question)
                self.captcha_label.show()
                self.captcha_entry.show()
        else:
            self.captcha_label.hide()
            self.captcha_entry.hide()
        if status.recovery_required:
            self.recovery_label.setText(
                "Chave de recuperação (ela não altera a senha mestra nem o TOTP):"
            )
            self.recovery_label.show()
            self.recovery_entry.show()
        else:
            self.recovery_label.hide()
            self.recovery_entry.hide()
        QTimer.singleShot(1000, self._refresh_security_status)

    def _authenticate(self):
        try:
            password = self.password_entry.text()
            if self.first_setup:
                self.authentication.configure_vault(
                    self.vault_name.text(),
                    password,
                    self.confirmation_entry.text(),
                    self.code_entry.text(),
                )
                key = self.authentication.recovery_key
                if key:
                    self.recovery_label.setText(
                        "Chave de recuperação — guarde-a separadamente:\n" + key
                    )
                    self.recovery_label.show()
                    self.recovery_entry.hide()
                    self.recovery_confirmation.show()
            else:
                status = self.authentication.get_authentication_status()
                if status.fail_closed:
                    raise ValueError(status.message)
                if status.lock_remaining > 0:
                    raise ValueError(
                        f"Autenticação bloqueada por mais {status.lock_remaining} segundos."
                    )
                if status.recovery_required:
                    key = self.recovery_entry.text().strip()
                    if not self.authentication.recover_authentication(key):
                        raise ValueError(
                            "Chave de recuperação inválida ou já consumida."
                        )
                    status = self.authentication.get_authentication_status()
                if status.captcha_required:
                    if not self.captcha_entry.text().strip():
                        raise ValueError("Resolva o CAPTCHA exibido antes da tentativa.")
                    if not self.authentication.verify_captcha(
                        self.captcha_entry.text().strip()
                    ):
                        raise ValueError("Resposta do CAPTCHA inválida ou expirada.")
                if not self.authentication.verify_complete_authentication(
                    password, self.code_entry.text(), activate_session=True
                ):
                    if not self.authentication.verify_totp(
                        self.code_entry.text(), activate_session=False
                    ):
                        raise ValueError("Código TOTP inválido ou expirado.")
                    raise ValueError("Senha mestra incorreta.")
            self.password = password
            super().accept()
        except (OSError, ValueError) as error:
            if self.notify_error is not None:
                self.notify_error("warning", "Falha na autenticação", str(error))
            else:
                QMessageBox.warning(self, "Falha na autenticação", str(error))


class VaultEntryDialog(QDialog):
    """Create or edit an entry while preserving KeePass custom properties."""

    def __init__(self, entry=None, mask_password=True, parent=None):
        super().__init__(parent)
        self.entry = entry
        self._protected_originals = {}
        self.setWindowTitle("Editar entrada" if entry else "Nova entrada")
        self.resize(620, 560)
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.title_entry = QLineEdit()
        self.username_entry = QLineEdit()
        self.password_entry = QLineEdit()
        self.password_entry.setEchoMode(
            QLineEdit.EchoMode.Password if mask_password else QLineEdit.EchoMode.Normal
        )
        self.password_toggle = QPushButton("Mostrar")
        self.password_toggle.clicked.connect(self._toggle_password)
        password_row = QHBoxLayout()
        password_row.addWidget(self.password_entry, 1)
        password_row.addWidget(self.password_toggle)
        self.url_entry = QLineEdit()
        self.notes_entry = QTextEdit()
        self._sensitive_fields = [
            self.title_entry,
            self.username_entry,
            self.password_entry,
            self.url_entry,
            self.notes_entry,
        ]
        self.category = QComboBox()
        for key, label in ENTRY_CATEGORIES.items():
            self.category.addItem(label, key)

        form.addRow("Título:", self.title_entry)
        form.addRow("Usuário:", self.username_entry)
        form.addRow("Senha:", password_row)
        form.addRow("URL:", self.url_entry)
        form.addRow("Categoria:", self.category)
        form.addRow("Notas:", self.notes_entry)
        layout.addLayout(form)

        layout.addWidget(QLabel("Campos personalizados (campos protegidos permanecem ocultos):"))
        self.properties = QTableWidget(0, 3)
        self.properties.setHorizontalHeaderLabels(("Campo", "Valor", "Protegido"))
        self.properties.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.properties, 1)
        property_buttons = QHBoxLayout()
        add_property = QPushButton("Adicionar campo")
        add_property.clicked.connect(self._add_property)
        remove_property = QPushButton("Remover campo")
        remove_property.clicked.connect(self._remove_property)
        self.reveal_protected = QCheckBox("Mostrar campos protegidos")
        self.reveal_protected.toggled.connect(self._toggle_protected_values)
        property_buttons.addWidget(add_property)
        property_buttons.addWidget(remove_property)
        property_buttons.addStretch(1)
        property_buttons.addWidget(self.reveal_protected)
        layout.addLayout(property_buttons)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._validate)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        if entry:
            self._load_entry(entry)

    def _toggle_password(self):
        visible = self.password_entry.echoMode() == QLineEdit.EchoMode.Password
        self.password_entry.setEchoMode(
            QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
        )
        self.password_toggle.setText("Ocultar" if visible else "Mostrar")

    def _load_entry(self, entry):
        self.title_entry.setText(entry.get("title", ""))
        self.username_entry.setText(entry.get("username", ""))
        self.password_entry.setText(entry.get("password", ""))
        self.url_entry.setText(entry.get("url", ""))
        notes = entry.get("notes", "")
        self.notes_entry.setPlainText(notes)
        properties = dict(entry.get("custom_properties", {}))
        category = properties.pop("entry_type", "login")
        index = self.category.findData(category)
        if index < 0:
            self.category.addItem(str(category), category)
            index = self.category.count() - 1
        self.category.setCurrentIndex(index)
        protected = set(entry.get("protected_properties", []))
        for key, value in properties.items():
            self._add_property(key, str(value), key in protected)

    def _add_property(self, key="", value="", protected=False):
        row = self.properties.rowCount()
        self.properties.insertRow(row)
        self.properties.setItem(row, 0, QTableWidgetItem(key))
        shown_value = "••••••" if protected and not self.reveal_protected.isChecked() else value
        value_item = QTableWidgetItem(shown_value)
        value_item.setData(Qt.ItemDataRole.UserRole, value if protected else None)
        self.properties.setItem(row, 1, value_item)
        protected_item = QTableWidgetItem()
        protected_item.setFlags(
            protected_item.flags() | Qt.ItemFlag.ItemIsUserCheckable
        )
        protected_item.setCheckState(
            Qt.CheckState.Checked if protected else Qt.CheckState.Unchecked
        )
        self.properties.setItem(row, 2, protected_item)

    def _remove_property(self):
        row = self.properties.currentRow()
        if row >= 0:
            self.properties.removeRow(row)

    def _toggle_protected_values(self, visible):
        for row in range(self.properties.rowCount()):
            key_item = self.properties.item(row, 0)
            value_item = self.properties.item(row, 1)
            protected_item = self.properties.item(row, 2)
            if not key_item or not value_item or not protected_item:
                continue
            if protected_item.checkState() != Qt.CheckState.Checked:
                continue
            original = value_item.data(Qt.ItemDataRole.UserRole)
            if visible:
                if value_item.text() == "••••••" and original is not None:
                    value_item.setText(original)
            elif value_item.text() != "••••••":
                value_item.setData(Qt.ItemDataRole.UserRole, value_item.text())
                value_item.setText("••••••")

    def _get_custom_properties(self):
        values = {"entry_type": str(self.category.currentData())}
        protected = []
        for row in range(self.properties.rowCount()):
            key_item = self.properties.item(row, 0)
            value_item = self.properties.item(row, 1)
            protected_item = self.properties.item(row, 2)
            if not key_item or not value_item or not protected_item:
                continue
            key = key_item.text().strip()
            if not key:
                continue
            value = value_item.text()
            original = value_item.data(Qt.ItemDataRole.UserRole)
            if (
                value == "••••••"
                and original is not None
            ):
                value = original
            if value.strip():
                values[key] = value
                if protected_item.checkState() == Qt.CheckState.Checked:
                    protected.append(key)
        return values, protected

    def _validate(self):
        if not self.title_entry.text().strip():
            QMessageBox.warning(self, "Entrada inválida", "Informe um título.")
            return
        url = self.url_entry.text().strip()
        if url:
            valid, _normalized, error = normalize_and_validate_url(url)
            if not valid:
                QMessageBox.warning(self, "URL inválida", error or "URL não permitida.")
                return
        super().accept()

    def values(self):
        properties, protected = self._get_custom_properties()
        return {
            "title": self.title_entry.text().strip(),
            "username": self.username_entry.text(),
            "password": self.password_entry.text(),
            "url": self.url_entry.text().strip(),
            "notes": self.notes_entry.toPlainText(),
            "custom_properties": properties,
            "protected_properties": protected,
        }

    def clear_sensitive_data(self):
        for field in self._sensitive_fields:
            field.clear()
        for row in range(self.properties.rowCount()):
            for column in range(self.properties.columnCount()):
                item = self.properties.item(row, column)
                if item is not None:
                    item.setText("")
                    item.setData(Qt.ItemDataRole.UserRole, None)
        self.entry = None
        self.reject()


class EntryDetailsDialog(QDialog):
    """Shows an entry only after explicit selection; secrets start masked."""

    def __init__(self, entry, copy_text, mask_password=True, parent=None):
        super().__init__(parent)
        self.entry = entry
        self.copy_text = copy_text
        self.setWindowTitle(entry.get("title", "Entrada"))
        self.resize(560, 500)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self._sensitive_fields = []
        self.url = entry.get("url", "")
        for label, key in (("Título:", "title"), ("Usuário:", "username"), ("URL:", "url")):
            value = QLineEdit(entry.get(key, ""))
            value.setReadOnly(True)
            self._sensitive_fields.append(value)
            form.addRow(label, value)
        self.password = QLineEdit(entry.get("password", ""))
        self.password.setReadOnly(True)
        self.password.setEchoMode(
            QLineEdit.EchoMode.Password if mask_password else QLineEdit.EchoMode.Normal
        )
        self.password_toggle = QPushButton("Mostrar")
        self.password_toggle.clicked.connect(self._toggle_password)
        password_row = QHBoxLayout()
        password_row.addWidget(self.password, 1)
        password_row.addWidget(self.password_toggle)
        copy_password = QPushButton("Copiar senha")
        copy_password.clicked.connect(lambda: self.copy_text(self.password.text()))
        password_row.addWidget(copy_password)
        form.addRow("Senha:", password_row)
        layout.addLayout(form)
        actions = QHBoxLayout()
        copy_username = QPushButton("Copiar usuário")
        copy_username.clicked.connect(
            lambda: self.copy_text(entry.get("username", ""))
        )
        open_url = QPushButton("Abrir link")
        open_url.setEnabled(bool(self.url))
        open_url.clicked.connect(self._open_url)
        actions.addWidget(copy_username)
        actions.addWidget(open_url)
        actions.addStretch(1)
        layout.addLayout(actions)
        layout.addWidget(QLabel("Notas:"))
        self.notes = QTextEdit()
        self.notes.setReadOnly(True)
        self.notes.setPlainText(entry.get("notes", ""))
        layout.addWidget(self.notes)
        custom = entry.get("custom_properties", {})
        if custom:
            layout.addWidget(QLabel("Campos personalizados:"))
            table = QTableWidget(0, 2)
            table.setHorizontalHeaderLabels(("Campo", "Valor"))
            table.horizontalHeader().setStretchLastSection(True)
            protected = set(entry.get("protected_properties", []))
            for key, value in custom.items():
                if key == "entry_type":
                    continue
                row = table.rowCount()
                table.insertRow(row)
                table.setItem(row, 0, QTableWidgetItem(key))
                item = QTableWidgetItem(
                    "••••••" if key in protected else str(value)
                )
                item.setData(Qt.ItemDataRole.UserRole, str(value))
                table.setItem(row, 1, item)
            self._protected_table = table
            self._protected_keys = protected
            self._protected_revealed = False
            reveal = QPushButton("Mostrar campos protegidos")
            reveal.clicked.connect(self._toggle_custom_visibility)
            layout.addWidget(reveal)
            layout.addWidget(table)
        else:
            self._protected_table = None
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.accept)
        layout.addWidget(buttons)

    def _open_url(self):
        valid, normalized_url, error = normalize_and_validate_url(self.url)
        if not valid:
            QMessageBox.warning(
                self, "URL inválida", error or "URL não permitida."
            )
            return
        if not QDesktopServices.openUrl(QUrl(normalized_url)):
            QMessageBox.warning(
                self, "Falha ao abrir link", "O Windows não conseguiu abrir o navegador."
            )

    def clear_sensitive_data(self):
        for field in self._sensitive_fields:
            field.clear()
        self.password.clear()
        self.notes.clear()
        if self._protected_table is not None:
            for row in range(self._protected_table.rowCount()):
                for column in range(self._protected_table.columnCount()):
                    item = self._protected_table.item(row, column)
                    if item is not None:
                        item.setText("")
                        item.setData(Qt.ItemDataRole.UserRole, None)
        self.entry = {}
        self.url = ""
        self.reject()

    def _toggle_password(self):
        visible = self.password.echoMode() == QLineEdit.EchoMode.Password
        self.password.setEchoMode(
            QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
        )
        self.password_toggle.setText("Ocultar" if visible else "Mostrar")

    def _toggle_custom_visibility(self):
        self._protected_revealed = not self._protected_revealed
        for row in range(self._protected_table.rowCount()):
            key = self._protected_table.item(row, 0).text()
            if key in self._protected_keys:
                item = self._protected_table.item(row, 1)
                item.setText(
                    str(item.data(Qt.ItemDataRole.UserRole))
                    if self._protected_revealed
                    else "••••••"
                )


class VaultPage(QWidget):
    """CRUD, search, backup, and explicitly revealed access to KeePass entries."""

    def __init__(
        self,
        manager,
        authentication: AuthenticationService,
        unlock_callback,
        lock_callback,
        copy_text,
        notify_action=None,
        parent=None,
    ):
        super().__init__(parent)
        self._real_manager = manager
        self.manager = manager
        self._demo_manager = None
        self._demo_mode = False
        self.authentication = authentication
        self.unlock_callback = unlock_callback
        self.lock_callback = lock_callback
        self.copy_text = copy_text
        self.notify_action = notify_action
        self.mask_passwords_by_default = True
        self._active_dialog = None
        self._all_entries = []
        self._active_category = "all"
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(10)

        self.demo_banner = QFrame()
        self.demo_banner.setObjectName("demoBanner")
        self.demo_banner.setStyleSheet(
            f"""
            QFrame#demoBanner {{
                background-color: rgba(139, 92, 246, 0.16);
                border: 1px solid {COLORS["primary"]};
                border-radius: 10px;
            }}
            QLabel#demoBannerTitle {{
                color: {COLORS["text"]};
                font-weight: 700;
            }}
            QLabel#demoBannerSubtitle {{
                color: {COLORS["muted"]};
            }}
            """
        )
        banner_layout = QHBoxLayout(self.demo_banner)
        banner_layout.setContentsMargins(12, 8, 12, 8)
        banner_layout.setSpacing(8)
        banner_title = QLabel("MODO DEMONSTRAÇÃO")
        banner_title.setObjectName("demoBannerTitle")
        banner_subtitle = QLabel(
            "Exemplos 100% fictícios em memória · Seu cofre KDBX real permanece isolado e intacto."
        )
        banner_subtitle.setObjectName("demoBannerSubtitle")
        banner_subtitle.setWordWrap(True)
        banner_layout.addWidget(banner_title)
        banner_layout.addWidget(banner_subtitle, 1)
        self.demo_banner.setVisible(False)
        layout.addWidget(self.demo_banner)

        self.hero = QFrame()
        self.hero.setObjectName("heroCard")
        hero_layout = QHBoxLayout(self.hero)
        hero_layout.setContentsMargins(16, 12, 16, 12)
        hero_layout.setSpacing(14)
        self.mascot_badge = MascotWidget("passwords", size=48, parent=self.hero)
        hero_layout.addWidget(self.mascot_badge)
        title_layout = QVBoxLayout()
        heading = QLabel("Meu Cofre de Senhas")
        heading.setObjectName("pageTitle")
        title_layout.addWidget(heading)
        self.state_label = QLabel()
        self.state_label.setObjectName("mutedText")
        title_layout.addWidget(self.state_label)
        hero_layout.addLayout(title_layout, 1)
        self.state_indicator = StatusIndicator()
        hero_layout.addWidget(self.state_indicator)

        self.unlock_button = AnimatedButton("Desbloquear")
        self.unlock_button.setObjectName("primaryButton")
        self.unlock_button.setIcon(phosphor_icon("lock-key-open", COLORS["white"]))
        self.unlock_button.clicked.connect(self._handle_unlock_clicked)
        self.lock_button = AnimatedButton("Bloquear")
        self.lock_button.setIcon(phosphor_icon("lock-key", COLORS["muted"]))
        self.lock_button.clicked.connect(self._handle_lock_clicked)
        hero_layout.addWidget(self.unlock_button)
        hero_layout.addWidget(self.lock_button)
        layout.addWidget(self.hero)

        toolbar = QFrame()
        toolbar.setObjectName("toolbarPanel")
        toolbar_layout = QHBoxLayout(toolbar)
        toolbar_layout.setContentsMargins(10, 7, 10, 7)
        self.search_entry = QLineEdit()
        self.search_entry.setObjectName("vaultSearch")
        self.search_entry.setClearButtonEnabled(True)
        self.search_entry.setPlaceholderText("Buscar senhas, contas ou serviços...")
        self.search_entry.returnPressed.connect(self.refresh)
        self.search_entry.setAccessibleName("Buscar no cofre")
        toolbar_layout.addWidget(self.search_entry, 1)
        self.search_button = AnimatedButton("Buscar")
        self.search_button.setIcon(phosphor_icon("magnifying-glass", COLORS["muted"]))
        self.search_button.clicked.connect(self.refresh)
        toolbar_layout.addWidget(self.search_button)
        self.add_button = AnimatedButton("Nova Senha")
        self.add_button.setObjectName("primaryButton")
        self.add_button.setIcon(phosphor_icon("plus", COLORS["white"]))
        self.add_button.clicked.connect(self.add_entry)
        toolbar_layout.addWidget(self.add_button)

        self.backup_controls = QWidget()
        backup_layout = QHBoxLayout(self.backup_controls)
        backup_layout.setContentsMargins(0, 0, 0, 0)
        backup_layout.setSpacing(6)
        self.backup_button = AnimatedButton("Backup")
        self.backup_button.setIcon(phosphor_icon("floppy-disk", COLORS["muted"]))
        self.backup_button.clicked.connect(self.backup)
        backup_layout.addWidget(self.backup_button)
        self.restore_button = AnimatedButton("Restaurar")
        self.restore_button.setIcon(phosphor_icon("arrow-counter-clockwise", COLORS["muted"]))
        self.restore_button.clicked.connect(self.restore)
        backup_layout.addWidget(self.restore_button)
        toolbar_layout.addWidget(self.backup_controls)

        self.refresh_button = AnimatedButton("Atualizar")
        self.refresh_button.setIcon(phosphor_icon("arrows-clockwise", COLORS["muted"]))
        self.refresh_button.clicked.connect(self.refresh)
        toolbar_layout.addWidget(self.refresh_button)
        layout.addWidget(toolbar)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        self.category_panel = QFrame()
        self.category_panel.setObjectName("categoryPanel")
        category_layout = QVBoxLayout(self.category_panel)
        category_layout.setContentsMargins(10, 12, 10, 10)
        category_title = QLabel("CATEGORIAS")
        category_title.setObjectName("fieldLabel")
        category_layout.addWidget(category_title)
        self.category_list = QListWidget()
        self.category_list.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.category_list.setAccessibleName("Categorias de senhas")
        self.category_list.currentItemChanged.connect(self._category_changed)
        category_layout.addWidget(self.category_list, 1)
        splitter.addWidget(self.category_panel)

        self.list_panel = QFrame()
        self.list_panel.setObjectName("panelCard")
        list_layout = QVBoxLayout(self.list_panel)
        list_layout.setContentsMargins(12, 10, 12, 10)
        list_heading = QHBoxLayout()
        list_title = QLabel("Minhas Contas")
        list_title.setObjectName("sectionTitle")
        list_heading.addWidget(list_title)
        list_heading.addStretch(1)
        self.entry_count_label = QLabel()
        self.entry_count_label.setObjectName("countBadge")
        list_heading.addWidget(self.entry_count_label)
        list_layout.addLayout(list_heading)
        self.table = QTableWidget(0, 4)
        self.table.setObjectName("vaultEntries")
        self.table.setHorizontalHeaderLabels(
            ("TIPO", "SERVIÇO / CONTA", "USUÁRIO", "MODIFICADO")
        )
        self.table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setAlternatingRowColors(True)
        self.table.cellDoubleClicked.connect(lambda _row, _column: self.view_entry())
        self.table.itemSelectionChanged.connect(self._selection_changed)
        list_layout.addWidget(self.table, 1)
        splitter.addWidget(self.list_panel)

        self.detail_panel = QFrame()
        self.detail_panel.setObjectName("detailPanel")
        detail_layout = QVBoxLayout(self.detail_panel)
        detail_layout.setContentsMargins(14, 12, 14, 12)
        detail_heading = QHBoxLayout()
        self.detail_title = QLabel("Detalhes da conta")
        self.detail_title.setObjectName("sectionTitle")
        detail_heading.addWidget(self.detail_title, 1)
        self.edit_button = AnimatedButton("Editar")
        self.edit_button.setIcon(phosphor_icon("pencil-simple", COLORS["muted"]))
        self.edit_button.clicked.connect(self.edit_entry)
        detail_heading.addWidget(self.edit_button)
        detail_layout.addLayout(detail_heading)

        self.detail_empty = MascotEmptyState(
            "passwords",
            title="Cofre de Senhas",
            description="Desbloqueie o cofre para ver suas senhas.",
            mascot_size=90,
            parent=self.detail_panel,
        )
        self.detail_empty.setObjectName("emptyState")
        detail_layout.addWidget(self.detail_empty)
        self.detail_content = QWidget()
        self.detail_content.setObjectName("vaultDetailContent")
        content_layout = QVBoxLayout(self.detail_content)
        content_layout.setContentsMargins(0, 6, 0, 0)
        content_layout.setSpacing(9)
        self.entry_title = QLabel()
        self.entry_title.setObjectName("entryTitle")
        self.entry_title.setWordWrap(True)
        content_layout.addWidget(self.entry_title)
        self.entry_category = QLabel()
        self.entry_category.setObjectName("mutedText")
        content_layout.addWidget(self.entry_category)

        self.credentials_panel = QWidget()
        credentials_layout = QVBoxLayout(self.credentials_panel)
        credentials_layout.setContentsMargins(0, 0, 0, 0)
        credentials_layout.setSpacing(6)
        credentials_layout.addWidget(self._field_label("EMAIL / USUÁRIO"))
        username_row = QHBoxLayout()
        self.username_field = QLineEdit()
        self.username_field.setReadOnly(True)
        username_row.addWidget(self.username_field, 1)
        self.copy_username_button = AnimatedButton()
        self.copy_username_button.setToolTip("Copiar usuário")
        self.copy_username_button.setAccessibleName("Copiar usuário")
        self.copy_username_button.setIcon(phosphor_icon("copy", COLORS["muted"]))
        self.copy_username_button.clicked.connect(self._copy_username)
        username_row.addWidget(self.copy_username_button)
        credentials_layout.addLayout(username_row)

        password_heading = QHBoxLayout()
        password_heading.addWidget(self._field_label("SENHA"))
        password_heading.addStretch(1)
        self.password_mask_status = QLabel("Oculta")
        self.password_mask_status.setObjectName("mutedText")
        password_heading.addWidget(self.password_mask_status)
        credentials_layout.addLayout(password_heading)
        password_row = QHBoxLayout()
        self.password_field = QLineEdit()
        self.password_field.setObjectName("monoValue")
        self.password_field.setReadOnly(True)
        self.password_field.setEchoMode(QLineEdit.EchoMode.Password)
        password_row.addWidget(self.password_field, 1)
        self.password_toggle = AnimatedButton()
        self.password_toggle.setToolTip("Mostrar senha")
        self.password_toggle.setAccessibleName("Mostrar ou ocultar senha")
        self.password_toggle.setIcon(phosphor_icon("eye", COLORS["muted"]))
        self.password_toggle.clicked.connect(self._toggle_password)
        password_row.addWidget(self.password_toggle)
        self.copy_password_button = AnimatedButton("Copiar")
        self.copy_password_button.setIcon(phosphor_icon("copy", COLORS["muted"]))
        self.copy_password_button.clicked.connect(self._copy_password)
        password_row.addWidget(self.copy_password_button)
        credentials_layout.addLayout(password_row)
        content_layout.addWidget(self.credentials_panel)

        content_layout.addWidget(self._field_label("SITE / LINK DIRETO"))
        self.url_field = QLineEdit()
        self.url_field.setReadOnly(True)
        content_layout.addWidget(self.url_field)
        content_layout.addWidget(self._field_label("ANOTAÇÕES"))
        self.notes_label = QLabel()
        self.notes_label.setObjectName("mutedText")
        self.notes_label.setWordWrap(True)
        self.notes_label.setMaximumHeight(80)
        content_layout.addWidget(self.notes_label)
        content_layout.addStretch(1)
        self.detail_scroll = QScrollArea()
        self.detail_scroll.setObjectName("vaultDetailScroll")
        self.detail_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.detail_scroll.setWidgetResizable(True)
        self.detail_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.detail_scroll.viewport().setAutoFillBackground(False)
        self.detail_scroll.viewport().setObjectName("vaultDetailViewport")
        self.detail_content.setAutoFillBackground(False)
        self.detail_scroll.setWidget(self.detail_content)
        detail_layout.addWidget(self.detail_scroll, 1)

        detail_actions = QHBoxLayout()
        self.view_button = AnimatedButton("Ver detalhes")
        self.view_button.setIcon(
            phosphor_icon("clock-counter-clockwise", COLORS["muted"])
        )
        self.view_button.clicked.connect(self.view_entry)
        self.delete_button = AnimatedButton("Excluir")
        self.delete_button.setIcon(phosphor_icon("trash", COLORS["muted"]))
        self.delete_button.clicked.connect(self.delete_entry)
        detail_actions.addWidget(self.view_button, 1)
        detail_actions.addWidget(self.delete_button, 1)
        detail_layout.addLayout(detail_actions)
        splitter.addWidget(self.detail_panel)

        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 1)
        splitter.setSizes([170, 520, 360])
        layout.addWidget(splitter, 1)

    @staticmethod
    def _field_label(text):
        label = QLabel(text)
        label.setObjectName("fieldLabel")
        return label

    def is_demo_mode(self):
        return self._demo_mode and getattr(self.manager, "IS_DEMO", False)

    def enter_demo_mode(self, demo_manager):
        """Switches VaultPage temporarily to an isolated in-memory demo vault."""
        if self._active_dialog is not None:
            self._active_dialog.clear_sensitive_data()
        self._demo_manager = demo_manager
        self._demo_mode = True
        self.manager = demo_manager
        blocker = QSignalBlocker(self.search_entry)
        self.search_entry.clear()
        del blocker
        self._active_category = "all"
        self.demo_banner.setVisible(True)
        self.refresh()
        self.ensure_demo_entry_selected()

    def ensure_demo_entry_selected(self):
        """Ensures a fictional entry is selected so detail/credential widgets are visible."""
        if not self.is_demo_mode():
            return
        if self._selected_entry() is not None:
            return
        if self.table.rowCount() == 0:
            blocker = QSignalBlocker(self.search_entry)
            self.search_entry.clear()
            del blocker
            self._active_category = "all"
            self.refresh()
        if self.table.rowCount() > 0:
            self.table.selectRow(0)

    def exit_demo_mode(self):
        """Discards temporary demo data and restores the real vault interface."""
        if self._active_dialog is not None:
            self._active_dialog.clear_sensitive_data()
        self._all_entries = []
        self.table.setRowCount(0)
        self._render_details(None)
        blocker = QSignalBlocker(self.search_entry)
        self.search_entry.clear()
        del blocker
        self._active_category = "all"
        if self._demo_manager is not None:
            self._demo_manager.discard()
        self._demo_manager = None
        self._demo_mode = False
        self.manager = self._real_manager
        self.demo_banner.setVisible(False)
        self.refresh()

    def _handle_unlock_clicked(self):
        if self.is_demo_mode():
            QMessageBox.information(
                self,
                "Modo Demonstração",
                "Você está no Cofre Demonstrativo.\n\n"
                "No uso normal, este botão solicita sua senha mestra e código TOTP "
                "para abrir o arquivo KDBX real.",
            )
            return
        self.unlock_callback()

    def _handle_lock_clicked(self):
        if self.is_demo_mode():
            QMessageBox.information(
                self,
                "Modo Demonstração",
                "Você está no Cofre Demonstrativo.\n\n"
                "O estado real de bloqueio e autenticação do seu cofre foi preservado "
                "e não é alterado durante o tutorial.",
            )
            return
        self.lock_callback()

    def is_unlocked(self):
        return not self.manager.is_database_locked()

    def refresh(self):
        self.table.setRowCount(0)
        if self.is_demo_mode():
            self.unlock_button.setEnabled(False)
            self.unlock_button.setVisible(False)
            self.lock_button.setVisible(True)
            self.lock_button.setEnabled(True)
            self.add_button.setEnabled(True)
            self.backup_button.setEnabled(True)
            self.restore_button.setEnabled(True)
            self.edit_button.setEnabled(False)
            self.delete_button.setEnabled(False)
            self.view_button.setEnabled(False)
            self.state_indicator.set_status("Modo Demonstração (Fictício)", True)
            self.state_label.setText(
                "Exemplos fictícios carregados apenas em memória · cofre real isolado."
            )
            self._all_entries = self.manager.get_all_entries()
            selected_category = self._active_category
            self._populate_categories(selected_category)
            self._filter_entries()
            return

        unlocked = self.is_unlocked()
        self.unlock_button.setEnabled(not unlocked)
        self.unlock_button.setVisible(not unlocked)
        self.lock_button.setVisible(unlocked)
        self.add_button.setEnabled(unlocked)
        self.backup_button.setEnabled(unlocked)
        self.edit_button.setEnabled(False)
        self.delete_button.setEnabled(False)
        self.view_button.setEnabled(False)
        self._all_entries = []
        if not unlocked:
            self.state_indicator.set_status("Cofre bloqueado", False)
            self.state_label.setText(
                "Desbloqueie ou configure o cofre para acessar suas entradas."
            )
            self.entry_count_label.setText("Dados ocultos")
            blocker = QSignalBlocker(self.category_list)
            self.category_list.clear()
            all_item = QListWidgetItem("Todas · —")
            all_item.setData(Qt.ItemDataRole.UserRole, "all")
            self.category_list.addItem(all_item)
            self.category_list.setCurrentItem(all_item)
            del blocker
            self._active_category = "all"
            self._render_details(None)
            return

        self.state_indicator.set_status("Cofre desbloqueado", True)
        self.state_label.setText(
            "Entradas e categorias carregadas do cofre KeePass local."
        )
        self._all_entries = self.manager.get_all_entries()
        selected_category = self._active_category
        self._populate_categories(selected_category)
        self._filter_entries()

    @staticmethod
    def _entry_category(entry):
        return str(
            entry.get("custom_properties", {}).get("entry_type", "login")
        )

    def _populate_categories(self, selected_category):
        counts = {}
        for entry in self._all_entries:
            category = self._entry_category(entry)
            counts[category] = counts.get(category, 0) + 1

        blocker = QSignalBlocker(self.category_list)
        self.category_list.clear()
        all_item = QListWidgetItem(f"Todas · {len(self._all_entries)}")
        all_item.setData(Qt.ItemDataRole.UserRole, "all")
        self.category_list.addItem(all_item)
        for key in sorted(counts, key=lambda value: ENTRY_CATEGORIES.get(value, value).casefold()):
            label = ENTRY_CATEGORIES.get(key, key)
            item = QListWidgetItem(f"{label}     {counts[key]}")
            item.setData(Qt.ItemDataRole.UserRole, key)
            self.category_list.addItem(item)
        matching = self.category_list.findItems(
            f"*", Qt.MatchFlag.MatchWildcard
        )
        selected_item = next(
            (
                item
                for item in matching
                if item.data(Qt.ItemDataRole.UserRole) == selected_category
            ),
            all_item,
        )
        self.category_list.setCurrentItem(selected_item)
        self._active_category = selected_item.data(Qt.ItemDataRole.UserRole)
        del blocker

    def _category_changed(self, current, _previous):
        if current is None or not self.is_unlocked():
            return
        self._active_category = current.data(Qt.ItemDataRole.UserRole)
        self._filter_entries()

    def _filter_entries(self):
        query = self.search_entry.text().strip()
        entries = self.manager.search_entries(query) if query else self._all_entries
        if self._active_category != "all":
            entries = [
                entry
                for entry in entries
                if self._entry_category(entry) == self._active_category
            ]
        self.table.setRowCount(0)
        for entry in entries:
            row = self.table.rowCount()
            self.table.insertRow(row)
            category = self._entry_category(entry)
            category = ENTRY_CATEGORIES.get(category, category or "Login")
            values = (
                category,
                entry.get("title", ""),
                entry.get("username", ""),
                entry.get("modified", ""),
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, entry)
                self.table.setItem(row, column, item)
        self.entry_count_label.setText(f"{len(entries)} entradas")
        self._render_details(None)
        if entries:
            self.table.selectRow(0)

    def _selected_entry(self):
        row = self.table.currentRow()
        item = self.table.item(row, 0) if row >= 0 else None
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _selection_changed(self):
        self._render_details(self._selected_entry())

    def _render_details(self, entry):
        self.password_field.clear()
        self.username_field.clear()
        self.url_field.clear()
        self.notes_label.clear()
        self.entry_title.clear()
        self.entry_category.clear()
        masked = self.mask_passwords_by_default
        self.password_field.setEchoMode(
            QLineEdit.EchoMode.Password if masked else QLineEdit.EchoMode.Normal
        )
        self.password_toggle.setIcon(
            phosphor_icon("eye" if masked else "eye-slash", COLORS["muted"])
        )
        self.password_toggle.setToolTip("Mostrar senha" if masked else "Ocultar senha")
        selected = entry is not None
        self.detail_empty.setVisible(not selected)
        self.detail_scroll.setVisible(selected)
        self.detail_content.setVisible(selected)
        self.edit_button.setEnabled(selected)
        self.delete_button.setEnabled(selected)
        self.view_button.setEnabled(selected)
        self.copy_username_button.setEnabled(selected)
        self.password_toggle.setEnabled(selected)
        self.copy_password_button.setEnabled(selected)
        self.password_mask_status.setText("Oculta" if masked else "Visível")
        if not selected:
            self.detail_title.setText("Detalhes da conta")
            self.detail_empty.setText(
                "Desbloqueie o cofre para ver suas senhas."
                if not self.is_unlocked()
                else "Selecione uma conta para ver os detalhes."
            )
            return

        self.detail_title.setText("Detalhes da conta")
        self.entry_title.setText(entry.get("title", "Sem título"))
        category = self._entry_category(entry)
        self.entry_category.setText(ENTRY_CATEGORIES.get(category, category))
        self.username_field.setText(entry.get("username", ""))
        self.password_field.setText(entry.get("password", ""))
        self.url_field.setText(entry.get("url", ""))
        self.notes_label.setText(entry.get("notes", "") or "Sem anotações.")

    def _toggle_password(self):
        visible = self.password_field.echoMode() == QLineEdit.EchoMode.Password
        self.password_field.setEchoMode(
            QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
        )
        self.password_mask_status.setText("Visível" if visible else "Oculta")
        self.password_toggle.setIcon(
            phosphor_icon("eye-slash" if visible else "eye", COLORS["muted"])
        )
        self.password_toggle.setToolTip("Ocultar senha" if visible else "Mostrar senha")

    def _copy_username(self):
        if self.username_field.text():
            self.copy_text(self.username_field.text())

    def _copy_password(self):
        if self.password_field.text():
            self.copy_text(self.password_field.text())

    def view_entry(self):
        entry = self._selected_entry()
        if entry is None:
            return
        display_entry = dict(entry)
        if self.is_demo_mode():
            title = display_entry.get("title", "Entrada")
            if not title.startswith("[Demonstração]"):
                display_entry["title"] = f"[Demonstração] {title}"
        dialog = EntryDetailsDialog(
            display_entry, self.copy_text, self.mask_passwords_by_default, self
        )
        self._execute_dialog(dialog)

    def _execute_dialog(self, dialog):
        self._active_dialog = dialog
        try:
            return dialog.exec()
        finally:
            self._active_dialog = None
            dialog.deleteLater()

    def clear_sensitive_data(self):
        if self._active_dialog is not None:
            self._active_dialog.clear_sensitive_data()
        if self._demo_mode:
            if self._demo_manager is not None:
                self._demo_manager.discard()
            self._demo_manager = None
            self._demo_mode = False
            self.manager = self._real_manager
            self.demo_banner.setVisible(False)
        self._all_entries = []
        self.table.setRowCount(0)
        self._render_details(None)

    def add_entry(self):
        if self.is_demo_mode():
            dialog = VaultEntryDialog(
                mask_password=self.mask_passwords_by_default, parent=self
            )
            dialog.setWindowTitle("Nova entrada (Demonstração — apenas em memória)")
            if self._execute_dialog(dialog) != QDialog.DialogCode.Accepted:
                return
            if self._demo_manager is not None and self._demo_manager.add_entry(**dialog.values()):
                self.refresh()
                if self.notify_action is not None:
                    self.notify_action(
                        "Simulação: entrada fictícia adicionada apenas em memória (cofre real intacto).",
                        "notification",
                    )
            return

        if not self.is_unlocked():
            QMessageBox.information(self, "Cofre bloqueado", "Desbloqueie o cofre primeiro.")
            return
        dialog = VaultEntryDialog(
            mask_password=self.mask_passwords_by_default, parent=self
        )
        if self._execute_dialog(dialog) != QDialog.DialogCode.Accepted:
            return
        if self.manager.add_entry(**dialog.values()):
            self.refresh()
            if self.notify_action is not None:
                self.notify_action("Entrada salva.", "entry_saved")

    def edit_entry(self):
        entry = self._selected_entry()
        if entry is None:
            return
        if self.is_demo_mode():
            dialog = VaultEntryDialog(
                entry=entry,
                mask_password=self.mask_passwords_by_default,
                parent=self,
            )
            dialog.setWindowTitle("Editar entrada (Demonstração — não altera KDBX)")
            if self._execute_dialog(dialog) != QDialog.DialogCode.Accepted:
                return
            if self._demo_manager is not None and self._demo_manager.update_entry(
                entry["entry_object"], **dialog.values()
            ):
                self.refresh()
                if self.notify_action is not None:
                    self.notify_action(
                        "Simulação: edição aplicada apenas aos dados fictícios em memória.",
                        "notification",
                    )
            return

        dialog = VaultEntryDialog(
            entry=entry,
            mask_password=self.mask_passwords_by_default,
            parent=self,
        )
        if self._execute_dialog(dialog) != QDialog.DialogCode.Accepted:
            return
        if self.manager.update_entry(entry["entry_object"], **dialog.values()):
            self.refresh()
            if self.notify_action is not None:
                self.notify_action("Alterações salvas.", "entry_saved")

    def delete_entry(self):
        entry = self._selected_entry()
        if entry is None:
            return
        if self.is_demo_mode():
            answer = QMessageBox.question(
                self,
                "Demonstração de Exclusão",
                f"No uso normal, esta opção exclui definitivamente a entrada “{entry['title']}” do arquivo KDBX.\n\n"
                "No modo demonstração, nenhum arquivo real é modificado. "
                "Deseja simular a remoção deste exemplo fictício apenas da lista em memória?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if (
                answer == QMessageBox.StandardButton.Yes
                and self._demo_manager is not None
                and self._demo_manager.delete_entry(entry["entry_object"])
            ):
                self.refresh()
                if self.notify_action is not None:
                    self.notify_action(
                        "Simulação: exemplo fictício removido apenas da memória.",
                        "notification",
                    )
            return

        answer = QMessageBox.question(
            self,
            "Excluir entrada",
            f"Excluir a entrada “{entry['title']}”?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            if self.manager.delete_entry(entry["entry_object"]):
                self.refresh()
                if self.notify_action is not None:
                    self.notify_action("Entrada excluída.", "notification")

    def backup(self):
        if self.is_demo_mode():
            QMessageBox.information(
                self,
                "Demonstração de Backup",
                "No uso real, esta função permite salvar uma cópia de segurança "
                "criptografada (.kdbx) do seu cofre, protegida por verificação HMAC.\n\n"
                "No modo demonstração, nenhum arquivo de backup é criado ou alterado.",
            )
            return

        path, _filter = QFileDialog.getSaveFileName(
            self, "Salvar backup", "forticore-backup.kdbx", "KeePass (*.kdbx)"
        )
        if path and self.manager.backup_database(path):
            if self.notify_action is not None:
                self.notify_action("Backup verificado criado.", "backup_completed")

    def restore(self):
        if self.is_demo_mode():
            QMessageBox.information(
                self,
                "Demonstração de Restauração",
                "No uso real, você escolhe um arquivo de backup (.kdbx), o sistema "
                "valida sua integridade e restaura o cofre após confirmação explícita.\n\n"
                "No modo demonstração, nenhum arquivo ou cofre real é alterado.",
            )
            return

        path, _filter = QFileDialog.getOpenFileName(
            self, "Selecionar backup", "", "KeePass (*.kdbx)"
        )
        if not path:
            return
        answer = QMessageBox.warning(
            self,
            "Restaurar backup",
            "A restauração substituirá o cofre atual. Continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        if self.is_unlocked():
            self.lock_callback()
        if self.manager.restore_database(path):
            self.refresh()
            if self.notify_action is not None:
                self.notify_action("Backup restaurado e verificado.", "backup_completed")

