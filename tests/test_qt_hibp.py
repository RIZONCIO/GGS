import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import datetime, timezone
from unittest.mock import patch

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox, QScrollArea

from ui.qt.security_page import SecurityPage
from utils.xposedornot_client import XonBreachResult


TEST_EMAIL = "account@integration-tests.example"


class FakeManager:
    db = None

    def is_database_locked(self):
        return True

    def database_exists(self):
        return False


class FakeAuthentication:
    session_active = False

    @staticmethod
    def password_hash_status():
        return "missing"

    @staticmethod
    def totp_status():
        return "missing"


class FakeXonClient:
    def __init__(self):
        self.email_calls = []

    @staticmethod
    def validate_email(email):
        if email.strip().lower() != TEST_EMAIL:
            raise ValueError("unexpected test email")
        return TEST_EMAIL

    def check_email(self, email):
        self.email_calls.append(email)
        return XonBreachResult(
            ("Sample Breach",),
            datetime.now(timezone.utc),
        )


@pytest.fixture(scope="module")
def application():
    app = QApplication.instance() or QApplication([])
    yield app


def _page(client=None):
    client = client or FakeXonClient()
    page = SecurityPage(
        FakeManager(),
        FakeAuthentication(),
        lambda: None,
        hibp_client=client,
    )
    return page, client


def test_page_initialization_never_makes_an_external_request(application):
    page, client = _page()
    assert client.email_calls == []
    assert "Nenhuma consulta realizada" in page.hibp_result.text()
    page.close()


def test_security_content_is_scrollable_when_the_window_is_short(application):
    page, _client = _page()
    page.resize(760, 520)
    page.show()
    application.processEvents()

    assert isinstance(page.content_scroll, QScrollArea)
    assert page.content_scroll.widget().objectName() == "securityPageContent"
    assert page.content_scroll.verticalScrollBarPolicy() == (
        Qt.ScrollBarPolicy.ScrollBarAsNeeded
    )
    assert page.content_scroll.verticalScrollBar().maximum() > 0

    page.content_scroll.verticalScrollBar().setValue(
        page.content_scroll.verticalScrollBar().maximum()
    )
    application.processEvents()
    assert page.hibp_group.isVisible()
    assert page.content_scroll.verticalScrollBar().value() > 0
    page.close()


def test_email_query_requires_explicit_consent(application):
    page, client = _page()
    page.hibp_email_entry.setText(TEST_EMAIL)

    with patch.object(
        QMessageBox,
        "question",
        return_value=QMessageBox.StandardButton.No,
    ), patch.object(page, "_start_worker") as start_worker:
        page._confirm_email_check()

    assert start_worker.call_count == 0
    assert client.email_calls == []
    assert "cancelada" in page.hibp_result.text()
    page.close()


def test_confirmed_email_query_shows_only_returned_incident_names(application):
    page, client = _page()
    page.hibp_email_entry.setText(TEST_EMAIL)

    with patch.object(
        QMessageBox,
        "question",
        return_value=QMessageBox.StandardButton.Yes,
    ), patch.object(page, "_start_worker") as start_worker:
        page._confirm_email_check()

    operation, action = start_worker.call_args.args
    assert operation == "email"
    assert page.hibp_email_entry.text() == ""
    result = action()
    assert client.email_calls == [TEST_EMAIL]
    page._on_hibp_complete("email", result, None)
    assert "Sample Breach" in page.hibp_result.text()
    assert "XposedOrNot" in page.hibp_timestamp.text()
    assert TEST_EMAIL not in page.hibp_result.text()
    page.close()
