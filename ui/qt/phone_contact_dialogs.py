"""Dialogs used by the Qt phone catalog."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from utils.phone_contacts import (
    PHONE_TYPES,
    contact_name,
    normalize_contact,
)


class ContactEditDialog(QDialog):
    def __init__(self, contact=None, parent=None):
        super().__init__(parent)
        self._contact = normalize_contact(contact or {})
        self._phone_rows = []
        self.setWindowTitle("Editar contato" if contact else "Novo contato")
        self.resize(620, 620)
        layout = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setObjectName("contactEditorScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.viewport().setObjectName("contactEditorViewport")
        content = QWidget()
        content.setObjectName("contactEditorContent")
        form = QFormLayout(content)
        self.first_name = QLineEdit(self._contact["first_name"])
        self.last_name = QLineEdit(self._contact["last_name"])
        self.email = QLineEdit(self._contact["email"])
        self.company = QLineEdit(self._contact["company"])
        self.category = QLineEdit(self._contact["category"])
        self.category.setPlaceholderText("Ex.: Família, Trabalho, Emergência")
        self.notes = QTextEdit()
        self.notes.setPlainText(self._contact["notes"])
        form.addRow("Nome:", self.first_name)
        form.addRow("Sobrenome:", self.last_name)

        phones_panel = QWidget()
        self.phones_layout = QVBoxLayout(phones_panel)
        self.phones_layout.setContentsMargins(0, 0, 0, 0)
        self.add_phone_button = QPushButton("Adicionar telefone")
        self.add_phone_button.clicked.connect(self._add_phone)
        self.phones_layout.addWidget(self.add_phone_button)
        for phone in self._contact["phones"]:
            self._add_phone(phone["number"], phone["type"])
        form.addRow("Telefones:", phones_panel)
        form.addRow("E-mail:", self.email)
        form.addRow("Empresa:", self.company)
        form.addRow("Categoria:", self.category)
        form.addRow("Observações:", self.notes)
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept_if_valid)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        if not self._phone_rows:
            self._add_phone()

    def _add_phone(self, number="", phone_type="other"):
        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        number_entry = QLineEdit(number)
        number_entry.setPlaceholderText("Número")
        type_combo = QComboBox()
        for key, label in PHONE_TYPES.items():
            type_combo.addItem(label, key)
        type_combo.setCurrentIndex(max(0, type_combo.findData(phone_type)))
        remove_button = QPushButton("Remover")
        remove_button.setEnabled(len(self._phone_rows) > 0)
        row_layout.addWidget(number_entry, 1)
        row_layout.addWidget(type_combo)
        row_layout.addWidget(remove_button)
        self.phones_layout.insertWidget(max(0, self.phones_layout.count() - 1), row)
        phone_row = (row, number_entry, type_combo, remove_button)
        self._phone_rows.append(phone_row)
        remove_button.clicked.connect(lambda: self._remove_phone(phone_row))
        self._update_remove_buttons()

    def _remove_phone(self, phone_row):
        if phone_row not in self._phone_rows:
            return
        self._phone_rows.remove(phone_row)
        phone_row[0].deleteLater()
        self._update_remove_buttons()

    def _update_remove_buttons(self):
        for phone_row in self._phone_rows:
            phone_row[3].setEnabled(len(self._phone_rows) > 1)

    def _accept_if_valid(self):
        values = self.values()
        if not contact_name(values) and not values["phones"]:
            from PySide6.QtWidgets import QMessageBox

            QMessageBox.warning(self, "Contato incompleto", "Informe um nome ou telefone.")
            return
        super().accept()

    def values(self):
        phones = []
        for phone_row in self._phone_rows:
            number = phone_row[1].text().strip()
            if number:
                phones.append(
                    {"number": number, "type": str(phone_row[2].currentData())}
                )
        return {
            "first_name": self.first_name.text().strip(),
            "last_name": self.last_name.text().strip(),
            "phones": phones,
            "email": self.email.text().strip(),
            "company": self.company.text().strip(),
            "category": self.category.text().strip(),
            "notes": self.notes.toPlainText().strip(),
        }


class ContactDetailsDialog(QDialog):
    def __init__(self, contact, copy_sensitive, parent=None):
        super().__init__(parent)
        self.contact = normalize_contact(contact)
        self.copy_sensitive = copy_sensitive
        self.setWindowTitle("Detalhes do contato")
        self.resize(560, 480)
        layout = QVBoxLayout(self)
        heading = QLabel(contact_name(self.contact) or "Contato sem nome")
        heading.setObjectName("pageTitle")
        layout.addWidget(heading)
        form = QFormLayout()
        for label, key in (
            ("E-mail:", "email"),
            ("Empresa:", "company"),
            ("Categoria:", "category"),
        ):
            value = QLineEdit(self.contact[key])
            value.setReadOnly(True)
            form.addRow(label, value)
        layout.addLayout(form)
        if self.contact["phones"]:
            layout.addWidget(QLabel("Telefones:"))
            for phone in self.contact["phones"]:
                row = QHBoxLayout()
                number = QLineEdit(phone["number"])
                number.setReadOnly(True)
                row.addWidget(QLabel(PHONE_TYPES[phone["type"]] + ":"))
                row.addWidget(number, 1)
                copy_button = QPushButton("Copiar")
                copy_button.clicked.connect(
                    self._copy_action(phone["number"])
                )
                row.addWidget(copy_button)
                layout.addLayout(row)
        layout.addWidget(QLabel("Observações:"))
        notes = QTextEdit()
        notes.setReadOnly(True)
        notes.setPlainText(self.contact["notes"])
        layout.addWidget(notes, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.accept)
        layout.addWidget(buttons)

    def _copy_action(self, value):
        def copy_value():
            self.copy_sensitive(value)

        return copy_value


class ContactImportPreviewDialog(QDialog):
    def __init__(self, contacts, duplicate_rows, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Pré-visualização da importação")
        self.resize(900, 520)
        self._contacts = [normalize_contact(contact) for contact in contacts]
        self._duplicate_rows = duplicate_rows
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(
                "Revise os contatos antes de salvá-los. Possíveis duplicados vêm "
                "desmarcados; marque-os somente se desejar importá-los mesmo assim."
            )
        )
        self.table = QTableWidget(len(self._contacts), 6)
        self.table.setHorizontalHeaderLabels(
            ("Importar", "Nome", "Telefone(s)", "E-mail", "Empresa", "Situação")
        )
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.horizontalHeader().setStretchLastSection(True)
        for row, contact in enumerate(self._contacts):
            include = QTableWidgetItem()
            include.setFlags(include.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            include.setCheckState(
                Qt.CheckState.Unchecked
                if duplicate_rows[row]
                else Qt.CheckState.Checked
            )
            self.table.setItem(row, 0, include)
            values = (
                contact_name(contact),
                ", ".join(phone["number"] for phone in contact["phones"]),
                contact["email"],
                contact["company"],
                "Possível duplicado" if duplicate_rows[row] else "Novo",
            )
            for column, value in enumerate(values, 1):
                self.table.setItem(row, column, QTableWidgetItem(value))
        layout.addWidget(self.table, 1)
        actions = QHBoxLayout()
        select_all = QPushButton("Selecionar todos")
        select_all.clicked.connect(
            lambda: self._set_all(Qt.CheckState.Checked)
        )
        select_none = QPushButton("Limpar seleção")
        select_none.clicked.connect(
            lambda: self._set_all(Qt.CheckState.Unchecked)
        )
        actions.addWidget(select_all)
        actions.addWidget(select_none)
        actions.addStretch(1)
        layout.addLayout(actions)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Importar selecionados")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _set_all(self, state):
        for row in range(self.table.rowCount()):
            self.table.item(row, 0).setCheckState(state)

    def selected_contacts(self):
        return [
            self._contacts[row]
            for row in range(self.table.rowCount())
            if self.table.item(row, 0).checkState() == Qt.CheckState.Checked
        ]


class ContactQrDialog(QDialog):
    _SHARE_FIELDS = (
        ("first_name", "Nome"),
        ("last_name", "Sobrenome"),
        ("email", "E-mail"),
        ("company", "Empresa"),
        ("category", "Categoria"),
        ("notes", "Observações"),
    )

    def __init__(self, contact, parent=None):
        super().__init__(parent)
        self._contact = normalize_contact(contact)
        self.setWindowTitle("Selecionar dados para QR Code")
        self.resize(500, 460)
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel("Marque somente os campos que deseja incluir no QR Code:")
        )
        self._field_checks = {}
        for key, label in self._SHARE_FIELDS:
            value = self._contact[key]
            if value:
                check = QCheckBox(f"{label}: {value}")
                check.setChecked(key in {"first_name", "last_name"})
                self._field_checks[key] = check
                layout.addWidget(check)
        self._phone_checks = []
        for phone in self._contact["phones"]:
            check = QCheckBox(
                f"Telefone ({PHONE_TYPES[phone['type']]}): {phone['number']}"
            )
            check.setChecked(True)
            self._phone_checks.append((phone, check))
            layout.addWidget(check)
        layout.addStretch(1)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Gerar QR Code")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def selected_contact(self):
        values = {
            key: self._contact[key]
            for key, check in self._field_checks.items()
            if check.isChecked()
        }
        values["phones"] = [
            phone for phone, check in self._phone_checks if check.isChecked()
        ]
        return normalize_contact(values)

    @staticmethod
    def show_qr(image_data, parent=None):
        dialog = QDialog(parent)
        dialog.setWindowTitle("Compartilhar contato por QR Code")
        dialog.setMinimumSize(360, 400)
        layout = QVBoxLayout(dialog)
        warning = QLabel(
            "Este QR Code contém somente os campos selecionados. "
            "Qualquer pessoa que o fotografar poderá ler esses dados."
        )
        warning.setWordWrap(True)
        layout.addWidget(warning)
        image = QLabel()
        pixmap = QPixmap()
        pixmap.loadFromData(image_data)
        image.setPixmap(
            pixmap.scaled(
                360,
                360,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(image, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.accept)
        layout.addWidget(buttons)
        dialog.exec()
