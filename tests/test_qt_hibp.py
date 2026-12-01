import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from ui.qt.security_page import SecurityPage, _HibpWorker
from utils.hibp_client import HibpBreachResult, HibpError, HibpSubscription


API_KEY = "00000000000000000000000000000000"
TEST_EMAIL = "account@hibp-integration-tests.com"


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


class MemoryCredentialStore:
    def __init__(self, api_key=None):
        self.api_key = api_key
        self.saved = []
        self.deleted = False

    def available(self):
        return True

    def get(self):
        return self.api_key

    def save(self, api_key):
        self.saved.append(api_key)
        self.api_key = api_key

    def delete(self):
        self.api_key = None
        self.deleted = True


class FakeHibpClient:
    def __init__(self):
        self.plan_calls = []
        self.email_calls = []

    @staticmethod
    def validate_email(email):
        if email.strip().lower() != TEST_EMAIL:
            raise ValueError("unexpected test email")
        return TEST_EMAIL

    def verify_subscription(self, api_key):
        self.plan_calls.append(api_key)
        return HibpSubscription(
            "Pro 1", True, (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
        )

    def check_email(self, email, api_key):
        self.email_calls.append((email, api_key))
        return HibpBreachResult(("Sample Breach",), datetime.now(timezone.utc))


@pytest.fixture(scope="module")
def application():
    app = QApplication.instance() or QApplication([])
    yield app


def _page(client=None, store=None):
    client = client or FakeHibpClient()
    store = store or MemoryCredentialStore()
    page = SecurityPage(
        FakeManager(),
        FakeAuthentication(),
        lambda: None,
        hibp_client=client,
        credential_store=store,
    )
    return page, client, store


def test_page_initialization_and_password_generation_never_make_hibp_requests(
    application,
):
    client = FakeHibpClient()
    page, client, store = _page(client, MemoryCredentialStore(API_KEY))

    assert client.plan_calls == []
    assert client.email_calls == []
    assert not page._subscription_verified
    assert not page.check_email_button.isEnabled()
    page.close()


def test_plan_check_requires_confirmation_before_network_or_key_storage(
    application,
):
    page, client, store = _page()
    page.hibp_key_entry.setText(API_KEY)
    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No), patch.object(
        page, "_start_worker"
    ) as start_worker:
        page._verify_hibp_plan()

    assert start_worker.call_count == 0
    assert client.plan_calls == []
    assert store.saved == []
    page.close()


def test_plan_check_saves_key_only_after_confirmed_entitled_response(application):
    page, client, store = _page()
    page.hibp_key_entry.setText(API_KEY)
    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes), patch.object(
        page, "_start_worker"
    ) as start_worker:
        page._verify_hibp_plan()

    operation, action = start_worker.call_args.args
    assert operation == "subscription"
    assert client.plan_calls == []
    result = action()
    assert client.plan_calls == [API_KEY]

    page._on_hibp_complete("subscription", result, None)
    assert store.saved == [API_KEY]
    assert page._subscription_verified
    assert page.check_email_button.isEnabled()
    assert "k-anonymity confirmado" in page.hibp_result.text()
    page.close()


def test_email_query_requires_its_own_consent_and_clears_the_input(application):
    page, client, _store = _page(store=MemoryCredentialStore(API_KEY))
    page._subscription_verified = True
    page.hibp_email_entry.setText(TEST_EMAIL)

    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No), patch.object(
        page, "_start_worker"
    ) as start_worker:
        page._confirm_email_check()
    assert start_worker.call_count == 0
    assert client.email_calls == []
    assert page.hibp_email_entry.text() == TEST_EMAIL

    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes), patch.object(
        page, "_start_worker"
    ) as start_worker:
        page._confirm_email_check()
    operation, action = start_worker.call_args.args
    assert operation == "email"
    assert page.hibp_email_entry.text() == ""
    result = action()
    assert client.email_calls == [(TEST_EMAIL, API_KEY)]
    page._on_hibp_complete("email", result, None)
    assert "Sample Breach" in page.hibp_result.text()
    assert "Have I Been Pwned" in page.hibp_timestamp.text()
    assert TEST_EMAIL not in page.hibp_result.text()
    page.close()


def test_missing_api_key_keeps_integration_unavailable_without_query(application):
    page, client, _store = _page()
    page.hibp_email_entry.setText(TEST_EMAIL)
    page._confirm_email_check()

    assert not page._subscription_verified
    assert client.email_calls == []
    assert "Verifique primeiro" in page.hibp_result.text()
    page.close()


def test_query_failure_keeps_error_state_distinct_and_never_echoes_email(application):
    page, _client, _store = _page()
    page._subscription_verified = True
    page._on_hibp_complete(
        "email",
        None,
        HibpError(
            "rate_limited", "O HIBP limitou as consultas."
        ),
    )

    assert "limitou" in page.hibp_result.text()
    assert TEST_EMAIL not in page.hibp_result.text()
    page.close()


def test_hibp_source_and_privacy_notice_are_visible(application):
    page, _client, _store = _page()
    text = " ".join(
        label.text()
        for label in page.hibp_group.findChildren(type(page.hibp_result))
    )

    assert "Have I Been Pwned" in text
    assert "6 caracteres do SHA-1" in text
    assert "endereço completo" in text
    assert "senha" in text.lower()
    page.close()


def test_unexpected_worker_errors_are_visible_without_logging_email(caplog):
    def fail_with_sensitive_error():
        raise RuntimeError(TEST_EMAIL)

    worker = _HibpWorker("email", fail_with_sensitive_error)
    completed = []
    worker.signals.completed.connect(lambda *args: completed.append(args))

    worker.run()

    assert TEST_EMAIL not in caplog.text
    assert "type=RuntimeError" in caplog.text
    assert completed[0][0] == "email"
    assert completed[0][1] is None
    assert completed[0][2].code == "unexpected"
