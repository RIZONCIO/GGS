import os
import subprocess
import sys
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pyotp
import pytest
from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit

from core.authentication_service import AuthenticationService
from core.keepass_manager import KeePassManager
from ui.qt.security_page import SecurityPage
from ui.qt.main_window import MainWindow
from ui.qt.vault_page import (
    EntryDetailsDialog,
    VaultAuthenticationDialog,
    VaultEntryDialog,
    VaultPage,
)


PASSWORD = "DisposableVault!987"


class MemoryConfig:
    def __init__(self, values=None):
        self.values = {
            "auto_backup": False,
            "auto_lock_minutes": 0,
            "auto_clear_clipboard_seconds": 0,
            "confirm_on_exit": False,
            "mask_passwords_by_default": True,
            "qt_visual_style": "aero_glass",
            "theme": "w7_light",
        }
        if values:
            self.values.update(values)

    def get(self, key, default=None):
        return self.values.get(key, default)

    def set(self, key, value):
        self.values[key] = value


@pytest.fixture(scope="module")
def application():
    app = QApplication.instance() or QApplication([])
    yield app


def _configured_services(directory):
    authentication = AuthenticationService(str(directory))
    secret = authentication.get_or_create_totp_secret()
    authentication.configure_vault(
        "Disposable Qt Test Vault",
        PASSWORD,
        PASSWORD,
        pyotp.TOTP(secret).now(),
    )
    notices = []

    def credentials():
        code = pyotp.TOTP(secret).now()
        if not authentication.verify_totp(code, activate_session=False):
            return None
        if not authentication.verify_master_password(PASSWORD):
            return None
        authentication.session_active = True
        return PASSWORD

    with patch("core.keepass_manager.get_pasta_cofre", return_value=str(directory)):
        manager = KeePassManager(
            config_manager=MemoryConfig(),
            credential_provider=credentials,
            notification_handler=lambda *notice: notices.append(notice),
            session_closer=authentication.close_session,
        )
    return manager, authentication, notices


def test_authentication_service_verifies_master_password_and_totp(tmp_path):
    authentication = AuthenticationService(str(tmp_path))
    secret = authentication.get_or_create_totp_secret()
    code = pyotp.TOTP(secret).now()

    authentication.configure_vault("Test Vault", PASSWORD, PASSWORD, code)

    assert authentication.password_hash_status() == "argon2id"
    assert authentication.totp_status() == "configured"
    assert authentication.verify_master_password(PASSWORD)
    assert not authentication.verify_master_password("wrong password")
    assert authentication.verify_totp(pyotp.TOTP(secret).now(), activate_session=False)
    assert not authentication.verify_totp("000000", activate_session=False)


def test_qt_authentication_dialog_configures_and_unlocks_with_totp(
    application, tmp_path
):
    authentication = AuthenticationService(str(tmp_path))
    setup_dialog = VaultAuthenticationDialog(authentication)
    secret = authentication.get_or_create_totp_secret()
    setup_dialog.vault_name.setText("Disposable Dialog Vault")
    setup_dialog.password_entry.setText(PASSWORD)
    setup_dialog.confirmation_entry.setText(PASSWORD)
    setup_dialog.code_entry.setText(pyotp.TOTP(secret).now())
    QTimer.singleShot(0, setup_dialog._authenticate)

    assert setup_dialog.exec() == setup_dialog.DialogCode.Accepted
    assert setup_dialog.password == PASSWORD

    authentication.close_session()
    unlock_dialog = VaultAuthenticationDialog(authentication)
    unlock_dialog.password_entry.setText(PASSWORD)
    unlock_dialog.code_entry.setText(pyotp.TOTP(secret).now())
    QTimer.singleShot(0, unlock_dialog._authenticate)

    assert unlock_dialog.exec() == unlock_dialog.DialogCode.Accepted
    assert unlock_dialog.password == PASSWORD
    assert authentication.session_active


def test_qt_vault_uses_disposable_keepass_for_crud_search_backup_and_lock(
    application, tmp_path
):
    manager, authentication, notices = _configured_services(tmp_path)
    assert manager.create_database()
    assert manager.add_entry(
        title="Disposable account",
        username="test-user",
        password="Hidden!Password42",
        url="https://example.test",
        notes="A disposable entry",
        custom_properties={"entry_type": "login", "recovery-code": "ABCD1234"},
        protected_properties=["recovery-code"],
    )

    page = VaultPage(
        manager,
        authentication,
        lambda: None,
        manager.close_database,
        lambda _value: None,
    )
    page.refresh()
    assert page.table.rowCount() == 1
    displayed = " ".join(
        page.table.item(0, column).text() for column in range(page.table.columnCount())
    )
    assert "Hidden!Password42" not in displayed
    assert page.table.item(0, 0).text() == "Login"
    assert page.entry_count_label.text() == "1 entradas"
    assert page.password_field.text() == "Hidden!Password42"
    assert page.password_field.echoMode() == QLineEdit.EchoMode.Password
    assert page.password_mask_status.text() == "Oculta"
    assert page.category_list.count() == 2
    page._toggle_password()
    assert page.password_field.echoMode() == QLineEdit.EchoMode.Normal
    page._toggle_password()
    assert page.password_field.echoMode() == QLineEdit.EchoMode.Password

    entry = manager.search_entries("Disposable")[0]
    dialog = EntryDetailsDialog(entry, lambda _value: None)
    assert dialog.password.echoMode() == QLineEdit.EchoMode.Password
    protected_row = next(
        row
        for row in range(dialog._protected_table.rowCount())
        if dialog._protected_table.item(row, 0).text() == "recovery-code"
    )
    assert dialog._protected_table.item(protected_row, 1).text() == "••••••"
    dialog.clear_sensitive_data()
    assert not dialog.password.text()
    assert not dialog.notes.toPlainText()

    assert manager.search_entries("test-user")[0]["title"] == "Disposable account"
    edit_dialog = VaultEntryDialog(entry=entry)
    edited_values = edit_dialog.values()
    assert edited_values["custom_properties"]["recovery-code"] == "ABCD1234"
    assert "recovery-code" in edited_values["protected_properties"]
    edit_dialog.close()
    assert manager.update_entry(
        entry["entry_object"],
        title="Updated disposable account",
        username="edited-user",
        password="Updated!Password42",
        url="https://example.test/updated",
        notes="Updated note",
        custom_properties=entry["custom_properties"],
        protected_properties=entry["protected_properties"],
    )
    backup_path = str(tmp_path / "disposable-backup.kdbx")
    assert manager.backup_database(backup_path)

    edited = manager.search_entries("Updated disposable")[0]
    assert manager.delete_entry(edited["entry_object"])
    assert manager.count_entries() == 0
    manager.close_database()
    page.refresh()
    assert page.table.rowCount() == 0
    assert not page.password_field.text()
    assert not page.add_button.isEnabled()
    assert "Desbloqueie" in page.state_label.text()
    assert not authentication.session_active

    assert manager.restore_database(backup_path)
    assert manager._verify_database_integrity()
    manager.close_database()
    restarted_authentication = AuthenticationService(str(tmp_path))
    with open(tmp_path / "chave_2fa.txt", "r", encoding="utf-8") as secret_file:
        secret = secret_file.read().strip()

    def credentials_after_restart():
        if not restarted_authentication.verify_totp(
            pyotp.TOTP(secret).now(), activate_session=False
        ):
            return None
        if not restarted_authentication.verify_master_password(PASSWORD):
            return None
        restarted_authentication.session_active = True
        return PASSWORD

    with patch("core.keepass_manager.get_pasta_cofre", return_value=str(tmp_path)):
        restarted_manager = KeePassManager(
            config_manager=MemoryConfig(),
            credential_provider=credentials_after_restart,
            notification_handler=lambda *notice: notices.append(notice),
            session_closer=restarted_authentication.close_session,
        )
    assert restarted_manager.open_database()
    restored = restarted_manager.search_entries("Updated disposable")
    assert len(restored) == 1
    assert restored[0]["username"] == "edited-user"
    assert restored[0]["custom_properties"]["recovery-code"] == "ABCD1234"

    security = SecurityPage(
        restarted_manager, restarted_authentication, restarted_manager.close_database
    )
    security.refresh()
    assert security.integrity.text() == "Verificada"
    assert security.password_hash.text() == "Argon2id configurado"
    assert security.totp.text() == "Configurado"
    assert security.kdf.text()

    restarted_manager.close_database()
    with open(restarted_manager.db_path, "ab") as vault_file:
        vault_file.write(b"tamper")
    assert not restarted_manager._verify_database_integrity()
    assert not restarted_manager.open_database()
    assert restarted_manager.is_database_locked()
    assert notices


def test_qt_inactivity_timer_locks_vault_and_closes_session(application, tmp_path):
    manager, authentication, _notices = _configured_services(tmp_path)
    assert manager.create_database()
    window = MainWindow(
        config_manager=MemoryConfig({"auto_lock_minutes": 1}),
        keepass_manager=manager,
        authentication_service=authentication,
    )
    assert not manager.is_database_locked()
    application.removeEventFilter(window)
    window._inactivity_timer.start(1)

    QTest.qWait(120)

    assert manager.is_database_locked()
    assert not authentication.session_active
    window.close()
    window.deleteLater()
    QTest.qWait(20)


def test_qt_vault_import_path_does_not_load_tkinter():
    script = (
        "import sys; import ui.qt.main_window; "
        "assert 'tkinter' not in sys.modules; "
        "assert 'assets.autenticacao_2fa' not in sys.modules"
    )
    environment = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )
    assert result.returncode == 0, result.stderr
