import os
import io

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
import zxingcpp
from PySide6.QtCore import QEvent
from PySide6.QtTest import QTest
from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QMessageBox,
    QScrollArea,
    QWidget,
)
from pykeepass import PyKeePass, create_database

from core.keepass_manager import KeePassManager
from ui.qt.phone_catalog_page import PhoneCatalogPage
from ui.qt.phone_contact_dialogs import ContactEditDialog
from ui.qt.theme_manager import stylesheet_for
from utils.phone_contacts import (
    contact_properties,
    export_contact_vcards,
    protected_contact_properties,
)


PASSWORD = "Disposable-Phone-Catalog-Password"


class _Config:
    @staticmethod
    def get(key, default=None):
        return False if key == "auto_backup" else default


class _FakeContactDialog:
    next_values = {}

    def __init__(self, _contact, _parent):
        pass

    def exec(self):
        return 1

    def values(self):
        return self.next_values


@pytest.fixture(scope="module")
def application():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture(autouse=True)
def cleanup_created_qt_widgets(application):
    existing = set(application.topLevelWidgets())
    yield
    for widget in set(application.topLevelWidgets()) - existing:
        widget.close()
        widget.deleteLater()
    application.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    application.processEvents()


def _disposable_manager(directory):
    database_path = directory / "synthetic-contacts.kdbx"
    create_database(str(database_path), password=PASSWORD)
    key_path = directory / ".hmac_key"
    key_path.write_bytes(b"synthetic-hmac-key-material-32bytes")

    manager = object.__new__(KeePassManager)
    manager.pasta_cofre = str(directory)
    manager.db_path = str(database_path)
    manager.hmac_key_path = str(key_path)
    manager.db = PyKeePass(str(database_path), password=PASSWORD)
    manager.master_password = PASSWORD
    manager._initialized = True
    manager._pending_save = False
    manager._auto_backup_in_progress = False
    manager.on_database_opened = None
    manager.config_manager = _Config()
    manager.credential_provider = lambda: PASSWORD
    manager.notifications = []
    manager.notification_handler = lambda *args: manager.notifications.append(args)
    manager.session_closer = lambda: None
    return manager


def _contact(identifier, first_name="Pessoa", phone="+1 555 0100"):
    return {
        "first_name": first_name,
        "last_name": "Fictícia",
        "phones": [{"number": phone, "type": "mobile"}],
        "email": "fictional@example.test",
        "company": "Empresa de Teste",
        "category": "Fictícios",
        "notes": "Registro sintético.",
        "id": identifier,
    }


def test_qt_catalog_crud_search_category_and_protected_storage(
    application, tmp_path, monkeypatch
):
    manager = _disposable_manager(tmp_path)
    notices = []
    page = PhoneCatalogPage(manager, lambda _value: None, lambda *args: notices.append(args))
    monkeypatch.setattr("ui.qt.phone_catalog_page.ContactEditDialog", _FakeContactDialog)
    _FakeContactDialog.next_values = _contact("new-contact")

    page.add_contact()
    saved = manager.get_contact_entries()
    assert len(saved) == 1
    assert saved[0]["entry"].group.name == "Catálogo Telefônico"
    assert saved[0]["entry"].is_custom_property_protected("phones")
    assert saved[0]["entry"].custom_properties["phones"]

    page.refresh()
    assert page.table.rowCount() == 1
    assert "Celular" in page.table.item(0, 1).text()
    page.search_entry.setText("fictional@example.test")
    assert page.table.rowCount() == 1
    page.search_entry.setText("não existe")
    assert page.table.rowCount() == 0
    page.search_entry.clear()
    page.category_filter.setCurrentText("Fictícios")
    assert page.table.rowCount() == 1

    page.table.selectRow(0)
    _FakeContactDialog.next_values = _contact(
        "new-contact", first_name="Pessoa Editada", phone="+1 555 0199"
    )
    page.edit_contact()
    edited = manager.get_contact_entries()[0]
    assert edited["first_name"] == "Pessoa Editada"
    assert edited["phones"]

    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *_args, **_kwargs: QMessageBox.StandardButton.Yes,
    )
    page.refresh()
    page.table.selectRow(0)
    page.delete_contact()
    assert manager.get_contact_entries() == []
    assert notices


def test_import_preview_marks_duplicates_and_defaults_them_unselected(application):
    from ui.qt.phone_contact_dialogs import ContactImportPreviewDialog

    contacts = [
        _contact("first"),
        _contact("duplicate", first_name="Pessoa Diferente"),
    ]
    dialog = ContactImportPreviewDialog(contacts, [False, True])

    assert dialog.table.item(0, 0).checkState() == Qt.CheckState.Checked
    assert dialog.table.item(1, 0).checkState() == Qt.CheckState.Unchecked
    selected = dialog.selected_contacts()
    assert len(selected) == 1
    assert selected[0]["first_name"] == contacts[0]["first_name"]
    assert selected[0]["phones"] == contacts[0]["phones"]


def test_catalog_marks_and_filters_duplicate_contacts(application, tmp_path):
    manager = _disposable_manager(tmp_path)
    for identifier, name in (("one", "Pessoa Um"), ("two", "Pessoa Dois")):
        values = _contact(identifier, first_name=name)
        assert manager.add_entry(
            title=f"Contato {identifier}",
            custom_properties=contact_properties(values, identifier),
            protected_properties=protected_contact_properties(),
            group_name="Catálogo Telefônico",
        )
    page = PhoneCatalogPage(manager, lambda _value: None)

    assert page.table.rowCount() == 2
    assert all(
        page.table.item(row, 5).text() == "Possível duplicado"
        for row in range(page.table.rowCount())
    )
    page.duplicates_only.setChecked(True)
    assert page.table.rowCount() == 2


def test_import_saves_in_responsive_timer_batches(application, tmp_path, monkeypatch):
    manager = _disposable_manager(tmp_path)
    page = PhoneCatalogPage(manager, lambda _value: None)
    page.show()
    application.processEvents()
    contacts = [
        _contact("first-import", phone="+1 555 0101"),
        _contact("second-import", phone="+1 555 0102"),
    ]

    class _SelectedImport:
        def __init__(self, _contacts, _duplicates, _parent):
            pass

        def exec(self):
            return 1

        def selected_contacts(self):
            return contacts

    monkeypatch.setattr(
        "ui.qt.phone_catalog_page.ContactImportPreviewDialog", _SelectedImport
    )
    page._import_preview(contacts)
    assert manager.get_contact_entries() == []
    assert page._import_progress.minimumWidth() >= 440
    assert "0/2 (0%)" in page._import_progress.labelText()

    for _attempt in range(50):
        if page._import_progress is None:
            break
        QTest.qWait(100)

    assert len(manager.get_contact_entries()) == 2, (
        page._import_saved,
        page._import_failed,
        page._import_cancelled,
        manager.notifications,
    )
    assert page._import_progress is None


def test_vcard_export_progress_is_sized_and_reports_completion(
    application, tmp_path, monkeypatch
):
    manager = _disposable_manager(tmp_path)
    page = PhoneCatalogPage(manager, lambda _value: None)
    page.show()
    contacts = [
        _contact("export-one", first_name="Pessoa Um", phone="+1 555 0111"),
        _contact("export-two", first_name="Pessoa Dois", phone="+1 555 0112"),
    ]
    page.contacts = contacts
    target = tmp_path / "synthetic-contacts.vcf"
    monkeypatch.setattr(
        QFileDialog,
        "getSaveFileName",
        lambda *_args, **_kwargs: (str(target), ""),
    )
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda *_args, **_kwargs: QMessageBox.StandardButton.Yes,
    )

    page.export_contacts(".vcf")

    progress = page._export_progress
    assert progress is not None
    assert progress.minimumWidth() >= 440
    assert "0/2 (0%)" in progress.labelText()
    for _attempt in range(50):
        if page._export_progress is None:
            break
        QTest.qWait(20)

    assert target.read_bytes().decode("utf-8-sig") == export_contact_vcards(contacts)
    assert page._export_progress is None


def test_contact_editor_scroll_and_category_popup_use_shared_dark_styles(application):
    previous_stylesheet = application.styleSheet()
    application.setStyleSheet(stylesheet_for())
    dialog = ContactEditDialog()
    try:
        scroll = dialog.findChild(QScrollArea, "contactEditorScroll")
        content = dialog.findChild(QWidget, "contactEditorContent")
        assert scroll is not None
        assert scroll.viewport().objectName() == "contactEditorViewport"
        assert content is not None
        dialog.show()
        application.processEvents()
        assert scroll.viewport().grab().toImage().pixelColor(5, 5).name().lower() == "#131224"
        assert content.grab().toImage().pixelColor(5, 5).name().lower() == "#131224"
        combo = dialog.findChild(QComboBox)
        combo.showPopup()
        application.processEvents()
        assert combo.view().grab().toImage().pixelColor(5, 5).name().lower() == "#1a182e"

        css = stylesheet_for()
        assert "QWidget#contactEditorContent" in css
        assert "QComboBox QAbstractItemView" in css
        assert "#131224" in css
        assert "#1A182E" in css
    finally:
        dialog.close()
        application.setStyleSheet(previous_stylesheet)


def test_qr_sharing_contains_only_explicitly_selected_fields(
    application, tmp_path, monkeypatch
):
    manager = _disposable_manager(tmp_path)
    values = _contact("qr-contact")
    assert manager.add_entry(
        title="Contato",
        custom_properties=contact_properties(values, values["id"]),
        protected_properties=protected_contact_properties(),
        group_name="Catálogo Telefônico",
    )
    page = PhoneCatalogPage(manager, lambda _value: None)
    page.table.selectRow(0)
    rendered = {}

    class _SelectedFields:
        def __init__(self, _contact, _parent):
            pass

        def exec(self):
            return 1

        def selected_contact(self):
            return {
                "first_name": "Pessoa",
                "phones": [{"number": "+1 555 0100", "type": "mobile"}],
            }

        @staticmethod
        def show_qr(image_data, _parent):
            rendered["image"] = image_data

    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda *_args, **_kwargs: QMessageBox.StandardButton.Yes,
    )
    monkeypatch.setattr("ui.qt.phone_catalog_page.ContactQrDialog", _SelectedFields)

    page.share_qr()

    barcodes = zxingcpp.read_barcodes(Image.open(io.BytesIO(rendered["image"])))
    assert len(barcodes) == 1
    assert "Pessoa" in barcodes[0].text
    assert "+1 555 0100" in barcodes[0].text
    assert "fictional@example.test" not in barcodes[0].text
    assert "Empresa de Teste" not in barcodes[0].text


def test_locked_vault_hides_contacts_and_disables_catalog_actions(application, tmp_path):
    manager = _disposable_manager(tmp_path)
    properties = contact_properties(_contact("locked-contact"), "locked-contact")
    assert manager.add_entry(
        title="Contato",
        custom_properties=properties,
        protected_properties=protected_contact_properties(),
        group_name="Catálogo Telefônico",
    )
    page = PhoneCatalogPage(manager, lambda _value: None)
    assert page.table.rowCount() == 1

    manager.close_database()
    page.refresh()

    assert page.table.rowCount() == 0
    assert page.contacts == []
    assert not page.add_button.isEnabled()
    assert "Cofre bloqueado" in page.state_label.text()


def test_contact_data_survives_kdbx_backup_and_restore(application, tmp_path):
    manager = _disposable_manager(tmp_path)
    properties = contact_properties(_contact("backup-contact"), "backup-contact")
    assert manager.add_entry(
        title="Contato",
        custom_properties=properties,
        protected_properties=protected_contact_properties(),
        group_name="Catálogo Telefônico",
    )
    backup_path = str(tmp_path / "synthetic-contacts-backup.kdbx")
    assert manager.backup_database(backup_path)

    contact_entry = manager.get_contact_entries()[0]["entry"]
    assert manager.delete_contact(contact_entry)
    assert manager.get_contact_entries() == []
    assert manager.restore_database(backup_path)
    assert manager.open_database()
    restored = manager.get_contact_entries()
    assert len(restored) == 1
    assert restored[0]["first_name"] == "Pessoa"
    assert restored[0]["entry"].is_custom_property_protected("phones")
