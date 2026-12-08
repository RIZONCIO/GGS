"""KeePass-backed contact catalog for the Qt pilot."""

import csv
import io
import uuid
from collections import deque
from pathlib import Path

import qrcode
from qrcode.exceptions import DataOverflowError
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QProgressDialog,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ui.qt.phone_contact_dialogs import (
    ContactDetailsDialog,
    ContactEditDialog,
    ContactImportPreviewDialog,
    ContactQrDialog,
)
from ui.widgets import MascotWidget
from utils.phone_contacts import (
    PHONE_TYPES,
    contact_name,
    contact_properties,
    duplicate_keys,
    export_contact_csv,
    export_contact_vcards,
    normalize_contact,
    parse_contact_csv,
    parse_vcard_contacts,
    protected_contact_properties,
)


_ALL_CATEGORIES = "Todas as categorias"


class PhoneCatalogPage(QWidget):
    """Keep personal contact data exclusively inside the unlocked KeePass vault."""

    def __init__(self, keepass_manager, copy_sensitive, notify_action=None, parent=None):
        super().__init__(parent)
        self.manager = keepass_manager
        self.copy_sensitive = copy_sensitive
        self.notify_action = notify_action
        self.contacts = []
        self._import_queue = []
        self._import_progress = None
        self._import_saved = 0
        self._import_failed = 0
        self._import_cancelled = False
        self._import_unprocessed = 0
        self._import_total = 0
        self._import_timer = QTimer(self)
        self._import_timer.setSingleShot(True)
        self._import_timer.timeout.connect(self._save_next_imported_contact)
        self._export_queue = deque()
        self._export_progress = None
        self._export_destination = None
        self._export_total = 0
        self._export_processed = 0
        self._export_timer = QTimer(self)
        self._export_timer.setSingleShot(True)
        self._export_timer.timeout.connect(self._export_next_vcard)
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        heading_row = QHBoxLayout()
        heading_row.setSpacing(12)
        self.mascot_badge = MascotWidget("contacts", size=48, parent=self)
        heading_row.addWidget(self.mascot_badge)
        heading = QLabel("Catálogo Telefônico")
        heading.setObjectName("pageTitle")
        heading_row.addWidget(heading)
        heading_row.addStretch(1)
        layout.addLayout(heading_row)

        actions = QHBoxLayout()
        self.add_button = QPushButton("Novo contato")
        self.add_button.clicked.connect(self.add_contact)
        self.edit_button = QPushButton("Editar")
        self.edit_button.clicked.connect(self.edit_contact)
        self.delete_button = QPushButton("Excluir")
        self.delete_button.clicked.connect(self.delete_contact)
        self.details_button = QPushButton("Detalhes")
        self.details_button.clicked.connect(self.view_contact)
        self.import_button = QPushButton("Importar VCF/CSV")
        self.import_button.clicked.connect(self.import_contacts)
        self.export_vcf_button = QPushButton("Exportar VCF")
        self.export_vcf_button.clicked.connect(lambda: self.export_contacts(".vcf"))
        self.export_csv_button = QPushButton("Exportar CSV")
        self.export_csv_button.clicked.connect(lambda: self.export_contacts(".csv"))
        self.qr_button = QPushButton("Compartilhar por QR")
        self.qr_button.clicked.connect(self.share_qr)
        self.refresh_button = QPushButton("Atualizar")
        self.refresh_button.clicked.connect(self.refresh)
        for button in (
            self.add_button,
            self.edit_button,
            self.delete_button,
            self.details_button,
            self.import_button,
            self.export_vcf_button,
            self.export_csv_button,
            self.qr_button,
            self.refresh_button,
        ):
            actions.addWidget(button)
        layout.addLayout(actions)

        filters = QHBoxLayout()
        self.search_entry = QLineEdit()
        self.search_entry.setPlaceholderText("Pesquisar nome, telefone, empresa ou categoria")
        self.search_entry.textChanged.connect(self._populate_table)
        filters.addWidget(self.search_entry, 1)
        self.category_filter = QComboBox()
        self.category_filter.addItem(_ALL_CATEGORIES)
        self.category_filter.currentIndexChanged.connect(self._populate_table)
        filters.addWidget(self.category_filter)
        self.duplicates_only = QCheckBox("Somente duplicados")
        self.duplicates_only.toggled.connect(self._populate_table)
        filters.addWidget(self.duplicates_only)
        layout.addLayout(filters)

        self.state_label = QLabel()
        layout.addWidget(self.state_label)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ("Nome", "Telefone(s)", "E-mail", "Empresa", "Categoria", "Situação")
        )
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSortingEnabled(True)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.itemDoubleClicked.connect(lambda: self.view_contact())
        layout.addWidget(self.table, 1)

    def _vault_unlocked(self):
        return not self.manager.is_database_locked()

    def refresh(self):
        selected_id = self._selected_contact_id()
        unlocked = self._vault_unlocked()
        for button in (
            self.add_button,
            self.edit_button,
            self.delete_button,
            self.details_button,
            self.import_button,
            self.export_vcf_button,
            self.export_csv_button,
            self.qr_button,
        ):
            button.setEnabled(unlocked)
        if not unlocked:
            self.clear_sensitive_data()
            self.state_label.setText(
                "Cofre bloqueado. Desbloqueie-o para acessar os contatos."
            )
            return

        self.contacts = []
        for record in self.manager.get_contact_entries():
            contact = normalize_contact(record)
            entry = record.get("entry")
            contact["id"] = record.get("id") or str(getattr(entry, "uuid", uuid.uuid4().hex))
            contact["entry"] = entry
            self.contacts.append(contact)
        self.state_label.setText(
            f"{len(self.contacts)} contato(s) protegido(s) no grupo "
            "Catálogo Telefônico do cofre KeePass."
        )
        self._update_categories()
        self._populate_table()
        if selected_id:
            self._select_contact(selected_id)

    def _update_categories(self):
        selected = self.category_filter.currentText()
        categories = sorted(
            {contact["category"] for contact in self.contacts if contact["category"]},
            key=str.casefold,
        )
        self.category_filter.blockSignals(True)
        self.category_filter.clear()
        self.category_filter.addItem(_ALL_CATEGORIES)
        self.category_filter.addItems(categories)
        index = self.category_filter.findText(selected)
        self.category_filter.setCurrentIndex(max(0, index))
        self.category_filter.blockSignals(False)

    def _populate_table(self):
        previous_sorting = self.table.isSortingEnabled()
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        if not self._vault_unlocked():
            self.table.setSortingEnabled(previous_sorting)
            return

        query = self.search_entry.text().casefold().strip()
        category = self.category_filter.currentText()
        duplicate_counts = {}
        for contact in self.contacts:
            for key in duplicate_keys(contact):
                duplicate_counts[key] = duplicate_counts.get(key, 0) + 1

        for contact in self.contacts:
            keys = duplicate_keys(contact)
            duplicate = any(duplicate_counts.get(key, 0) > 1 for key in keys)
            searchable = " ".join(
                (
                    contact_name(contact),
                    " ".join(phone["number"] for phone in contact["phones"]),
                    contact["email"],
                    contact["company"],
                    contact["category"],
                )
            ).casefold()
            if query and query not in searchable:
                continue
            if category != _ALL_CATEGORIES and contact["category"] != category:
                continue
            if self.duplicates_only.isChecked() and not duplicate:
                continue
            phones = ", ".join(
                f"{phone['number']} ({PHONE_TYPES[phone['type']]})"
                for phone in contact["phones"]
            )
            values = (
                contact_name(contact),
                phones,
                contact["email"],
                contact["company"],
                contact["category"],
                "Possível duplicado" if duplicate else "",
            )
            row = self.table.rowCount()
            self.table.insertRow(row)
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, contact["id"])
                    if duplicate:
                        item.setToolTip("Possível contato duplicado.")
                self.table.setItem(row, column, item)
        self.table.setSortingEnabled(previous_sorting)
        self.table.resizeColumnsToContents()

    def _selected_contact_id(self):
        row = self.table.currentRow()
        item = self.table.item(row, 0) if row >= 0 else None
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _selected_contact(self):
        identifier = self._selected_contact_id()
        return next((contact for contact in self.contacts if contact["id"] == identifier), None)

    def _select_contact(self, identifier):
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item and item.data(Qt.ItemDataRole.UserRole) == identifier:
                self.table.selectRow(row)
                return

    def add_contact(self):
        self._edit_dialog()

    def edit_contact(self):
        contact = self._selected_contact()
        if contact:
            self._edit_dialog(contact)

    def _edit_dialog(self, contact=None):
        if not self._vault_unlocked():
            self.refresh()
            return
        dialog = ContactEditDialog(contact, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        values = dialog.values()
        identifier = contact["id"] if contact else uuid.uuid4().hex
        properties = contact_properties(values, identifier)
        if contact:
            saved = self.manager.update_entry(
                contact["entry"],
                title=f"Contato {identifier}",
                username="",
                password="",
                url="",
                notes="",
                custom_properties=properties,
                protected_properties=protected_contact_properties(),
            )
        else:
            saved = self.manager.add_entry(
                title=f"Contato {identifier}",
                custom_properties=properties,
                protected_properties=protected_contact_properties(),
                group_name="Catálogo Telefônico",
            )
        if not saved:
            self._show_error("Falha ao salvar", "O KeePass não confirmou o salvamento do contato.")
            return
        self.refresh()
        self._select_contact(identifier)
        self._notify("Contato salvo no cofre.", "entry_saved")

    def delete_contact(self):
        contact = self._selected_contact()
        if not contact:
            return
        answer = QMessageBox.question(
            self,
            "Excluir contato",
            "O contato será removido permanentemente do cofre. Continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            if not self.manager.delete_contact(contact["entry"]):
                raise OSError("O KeePass não confirmou a exclusão.")
        except (OSError, ValueError, RuntimeError) as error:
            self._show_error("Falha ao excluir contato", str(error))
            return
        self.refresh()
        self._notify("Contato removido do cofre.", "notification")

    def view_contact(self):
        contact = self._selected_contact()
        if contact and self._vault_unlocked():
            ContactDetailsDialog(contact, self.copy_sensitive, self).exec()

    def import_contacts(self):
        if not self._vault_unlocked():
            self.refresh()
            return
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Importar contatos",
            "",
            "Contatos (*.vcf *.vcard *.csv);;Todos os arquivos (*)",
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8-sig", newline="") as source:
                text = source.read()
            contacts = (
                parse_vcard_contacts(text)
                if Path(path).suffix.lower() in {".vcf", ".vcard"}
                else parse_contact_csv(text)
            )
        except (OSError, UnicodeError, ValueError, csv.Error) as error:
            self._show_error("Falha na importação", str(error))
            return
        self._import_preview(contacts)

    def _import_preview(self, incoming):
        existing_keys = {
            key for contact in self.contacts for key in duplicate_keys(contact)
        }
        seen_keys = set(existing_keys)
        duplicate_rows = []
        for contact in incoming:
            keys = duplicate_keys(contact)
            duplicate_rows.append(any(key in seen_keys for key in keys))
            seen_keys.update(keys)
        dialog = ContactImportPreviewDialog(incoming, duplicate_rows, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        selected = dialog.selected_contacts()
        if not selected:
            return
        self._import_queue = deque(selected)
        self._import_saved = 0
        self._import_failed = 0
        self._import_cancelled = False
        self._import_unprocessed = 0
        self._import_progress = QProgressDialog(
            self
        )
        self._import_total = len(self._import_queue)
        self._configure_progress_dialog(
            self._import_progress,
            "Importando contatos",
            self._progress_text("Salvando contatos no cofre KeePass", 0, self._import_total),
            self._import_total,
        )
        self._import_progress.show()
        self._import_timer.start(0)

    def _save_next_imported_contact(self):
        if self._import_progress is None:
            return
        if self._import_cancelled:
            self._finish_import()
            return
        if not self._vault_unlocked():
            self._import_cancelled = True
            self._import_unprocessed = len(self._import_queue)
            self._import_queue.clear()
            self._finish_import()
            return
        if not self._import_queue:
            self._finish_import()
            return

        contact = self._import_queue.popleft()
        identifier = uuid.uuid4().hex
        properties = contact_properties(contact, identifier)
        try:
            saved = self.manager.add_entry(
                title=f"Contato {identifier}",
                custom_properties=properties,
                protected_properties=protected_contact_properties(),
                group_name="Catálogo Telefônico",
            )
        except (OSError, ValueError, RuntimeError):
            saved = False
        if saved:
            self._import_saved += 1
        else:
            self._import_failed += 1
        processed = self._import_saved + self._import_failed
        self._import_progress.setValue(processed)
        self._import_progress.setLabelText(
            self._progress_text(
                "Salvando contatos no cofre KeePass",
                processed,
                self._import_total,
            )
        )
        self._import_timer.start(0)

    def _finish_import(self):
        remaining = (
            self._import_unprocessed
            if self._import_cancelled
            else len(self._import_queue)
        )
        self._import_queue.clear()
        progress = self._import_progress
        self._import_progress = None
        if progress is not None:
            progress.close()
            progress.deleteLater()
        self.refresh()
        result = (
            f"Importação: {self._import_saved} contato(s) salvo(s), "
            f"{self._import_failed} falha(s)"
        )
        if self._import_cancelled:
            result += f", {remaining} não processado(s) após cancelamento."
        else:
            result += "."
        self._import_total = 0
        self._notify(result, "notification")

    def export_contacts(self, extension):
        if not self._vault_unlocked():
            self.refresh()
            return
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Exportar contatos",
            "",
            "vCard (*.vcf)" if extension == ".vcf" else "CSV (*.csv)",
        )
        if not path:
            return
        if not path.lower().endswith(extension):
            path += extension
        answer = QMessageBox.warning(
            self,
            "Exportação sem criptografia",
            "O arquivo exportado pode conter dados pessoais sem criptografia. "
            "Salve-o apenas em um local protegido. Continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        contacts = list(self.contacts)
        if extension == ".vcf":
            self._begin_vcard_export(path, contacts)
            return
        try:
            output = export_contact_csv(contacts)
            with open(path, "w", encoding="utf-8-sig", newline="") as destination:
                destination.write(output)
        except (OSError, UnicodeError, ValueError) as error:
            self._show_error("Falha na exportação", str(error))
            return
        self._notify("Contatos exportados. Proteja o arquivo gerado.", "notification")

    @staticmethod
    def _progress_text(action, completed, total):
        percentage = int(completed * 100 / total) if total else 100
        return f"{action}: {completed}/{total} ({percentage}%)."

    @staticmethod
    def _configure_progress_dialog(progress, title, label_text, maximum):
        label = QLabel(label_text)
        label.setWordWrap(True)
        label.setMinimumWidth(390)
        progress.setWindowTitle(title)
        progress.setLabel(label)
        progress.setRange(0, maximum)
        progress.setCancelButton(None)
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        progress.setAutoClose(False)
        progress.setAutoReset(False)
        progress.setMinimumWidth(440)
        progress.setMinimumHeight(130)
        progress.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)

    def _begin_vcard_export(self, path, contacts):
        if not contacts:
            try:
                with open(path, "w", encoding="utf-8-sig", newline=""):
                    pass
            except OSError as error:
                self._show_error("Falha na exportação", str(error))
                return
            self._notify("Contatos exportados. Proteja o arquivo gerado.", "notification")
            return
        try:
            self._export_destination = open(
                path, "w", encoding="utf-8-sig", newline=""
            )
        except OSError as error:
            self._show_error("Falha na exportação", str(error))
            return

        self._export_queue = deque(contacts)
        self._export_total = len(self._export_queue)
        self._export_processed = 0
        self._export_progress = QProgressDialog(self)
        self._configure_progress_dialog(
            self._export_progress,
            "Exportando contatos",
            self._progress_text("Exportando arquivos vCard", 0, self._export_total),
            self._export_total,
        )
        self._export_progress.show()
        self.export_vcf_button.setEnabled(False)
        self.export_csv_button.setEnabled(False)
        self._export_timer.start(0)

    def _export_next_vcard(self):
        if self._export_progress is None:
            return
        if not self._vault_unlocked():
            self._finish_vcard_export(
                RuntimeError("O cofre foi bloqueado antes de concluir a exportação.")
            )
            return
        if not self._export_queue:
            self._finish_vcard_export()
            return

        contact = self._export_queue.popleft()
        try:
            self._export_destination.write(export_contact_vcards([contact]))
        except (OSError, UnicodeError, ValueError) as error:
            self._finish_vcard_export(error)
            return

        self._export_processed += 1
        self._export_progress.setValue(self._export_processed)
        self._export_progress.setLabelText(
            self._progress_text(
                "Exportando arquivos vCard",
                self._export_processed,
                self._export_total,
            )
        )
        self._export_timer.start(0)

    def _finish_vcard_export(self, error=None):
        self._export_timer.stop()
        destination = self._export_destination
        self._export_destination = None
        if destination is not None:
            try:
                destination.close()
            except OSError as close_error:
                error = error or close_error

        progress = self._export_progress
        self._export_progress = None
        if progress is not None:
            progress.close()
            progress.deleteLater()
        self._export_queue.clear()
        self._export_total = 0
        self._export_processed = 0
        self.export_vcf_button.setEnabled(self._vault_unlocked())
        self.export_csv_button.setEnabled(self._vault_unlocked())
        if error is not None:
            self._show_error("Falha na exportação", str(error))
            return
        self._notify("Contatos exportados. Proteja o arquivo gerado.", "notification")

    def share_qr(self):
        contact = self._selected_contact()
        if not contact or not self._vault_unlocked():
            return
        answer = QMessageBox.warning(
            self,
            "Compartilhamento por QR Code",
            "Um QR Code com dados pessoais pode ser fotografado por terceiros. "
            "Selecione somente as informações necessárias. Gerar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        selection = ContactQrDialog(contact, self)
        if selection.exec() != QDialog.DialogCode.Accepted:
            return
        selected = selection.selected_contact()
        if not selected:
            QMessageBox.information(self, "QR Code", "Selecione ao menos um dado para compartilhar.")
            return
        if not contact_name(selected) and not selected["phones"]:
            QMessageBox.information(
                self,
                "QR Code",
                "Selecione também o nome ou pelo menos um telefone para formar o vCard.",
            )
            return
        payload = export_contact_vcards([selected])
        if len(payload.encode("utf-8")) > 2900:
            self._show_error(
                "QR Code grande demais",
                "Reduza os campos selecionados para que o contato caiba em um QR Code.",
            )
            return
        try:
            image = qrcode.make(payload)
        except (DataOverflowError, OSError, ValueError) as error:
            self._show_error("Falha ao gerar QR Code", str(error))
            return
        image_bytes = io.BytesIO()
        image.save(image_bytes, format="PNG")
        ContactQrDialog.show_qr(image_bytes.getvalue(), self)

    def clear_sensitive_data(self):
        if self._import_progress is not None:
            self._import_cancelled = True
            self._import_unprocessed = len(self._import_queue)
            self._import_queue.clear()
            self._import_timer.start(0)
        self.contacts.clear()
        self.search_entry.clear()
        self.category_filter.setCurrentIndex(0)
        self.duplicates_only.setChecked(False)
        self.table.setRowCount(0)
        self.state_label.setText("Contatos removidos da memória da interface.")

    def closeEvent(self, event):
        self._import_timer.stop()
        self._import_queue.clear()
        if self._import_progress is not None:
            self._import_progress.close()
            self._import_progress.deleteLater()
            self._import_progress = None
        super().closeEvent(event)

    def _notify(self, message, sound_event):
        if self.notify_action:
            self.notify_action(message, sound_event)
        else:
            self.state_label.setText(message)

    def _show_error(self, title, message):
        QMessageBox.critical(self, title, message)
