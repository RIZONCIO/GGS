import hashlib
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.error import HTTPError, URLError

import pytest

from utils.hibp_client import (
    HIBP_API_BASE,
    HIBP_USER_AGENT,
    CredentialStoreUnavailable,
    HibpClient,
    HibpCredentialStore,
    HibpError,
)


API_KEY = "00000000000000000000000000000000"
TEST_EMAIL = "account@hibp-integration-tests.com"


class FakeResponse:
    def __init__(self, status, payload):
        self.status = status
        self._body = (
            payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        )

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, _limit):
        return self._body


class MemoryKeyring:
    class Backend:
        priority = 1

    class errors:
        PasswordDeleteError = KeyError

    def __init__(self):
        self.values = {}

    def get_keyring(self):
        return self.Backend()

    def set_password(self, service, username, password):
        self.values[(service, username)] = password

    def get_password(self, service, username):
        return self.values.get((service, username))

    def delete_password(self, service, username):
        del self.values[(service, username)]


def _client_for(status, payload, requests=None):
    def opener(request, **_kwargs):
        if requests is not None:
            requests.append(request)
        return FakeResponse(status, payload)

    return HibpClient(opener=opener)


def test_secure_api_key_store_uses_native_keyring_and_never_plaintext_fallback():
    keyring = MemoryKeyring()
    store = HibpCredentialStore(keyring)
    store.save(API_KEY)

    assert store.available()
    assert store.get() == API_KEY
    assert len(keyring.values) == 1
    store.delete()
    assert store.get() is None

    class UnsafeKeyring(MemoryKeyring):
        class Backend:
            priority = 0

    with pytest.raises(CredentialStoreUnavailable, match="texto simples"):
        HibpCredentialStore(UnsafeKeyring()).save(API_KEY)


def test_email_query_sends_only_six_hash_characters_with_https_and_required_headers():
    email_hash = hashlib.sha1(TEST_EMAIL.encode("utf-8")).hexdigest().upper()
    suffix = email_hash[6:]
    requests = []
    client = _client_for(
        200,
        [
            {"hashSuffix": "F" * 34, "websites": ["Unrelated"]},
            {"hashSuffix": suffix, "websites": ["Sample Breach"]},
        ],
        requests,
    )

    result = client.check_email(TEST_EMAIL, API_KEY)

    request = requests[0]
    assert request.full_url == f"{HIBP_API_BASE}/breachedAccount/range/{email_hash[:6]}"
    assert TEST_EMAIL not in request.full_url
    assert request.full_url.startswith("https://")
    assert request.get_header("Hibp-api-key") == API_KEY
    assert request.get_header("User-agent") == HIBP_USER_AGENT
    assert result.breach_names == ("Sample Breach",)
    assert result.checked_at.tzinfo == timezone.utc


def test_email_is_normalized_locally_and_no_matching_suffix_is_a_clean_result():
    email_hash = hashlib.sha1(TEST_EMAIL.lower().encode("utf-8")).hexdigest().upper()
    requests = []
    client = _client_for(
        200,
        [{"hashSuffix": "F" * 34, "websites": ["Not this account"]}],
        requests,
    )

    result = client.check_email(f"  {TEST_EMAIL.upper()}  ", API_KEY)

    assert requests[0].full_url.endswith(email_hash[:6])
    assert result.breach_names == ()


def test_empty_hash_range_is_distinct_from_a_matched_result():
    result = _client_for(404, None).check_email(TEST_EMAIL, API_KEY)

    assert result.breach_names == ()


def test_subscription_check_verifies_real_k_anon_entitlement_and_expiry():
    until = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    client = _client_for(
        200,
        {
            "SubscriptionName": "Pro 1",
            "IncludesKAnon": True,
            "SubscribedUntil": until,
        },
    )
    subscription = client.verify_subscription(API_KEY)
    assert subscription.name == "Pro 1"
    assert subscription.includes_k_anon

    no_k_anon = _client_for(
        200,
        {
            "SubscriptionName": "Core 1",
            "IncludesKAnon": False,
            "SubscribedUntil": until,
        },
    )
    with pytest.raises(HibpError) as error:
        no_k_anon.verify_subscription(API_KEY)
    assert error.value.code == "plan_unavailable"

    expired = _client_for(
        200,
        {
            "SubscriptionName": "Pro 1",
            "IncludesKAnon": True,
            "SubscribedUntil": "2000-01-01T00:00:00Z",
        },
    )
    with pytest.raises(HibpError) as error:
        expired.verify_subscription(API_KEY)
    assert error.value.code == "subscription_expired"


@pytest.mark.parametrize(
    ("status", "code"),
    [(401, "unauthorized"), (403, "plan_unavailable"), (429, "rate_limited"), (503, "service_unavailable")],
)
def test_hibp_http_failures_remain_distinct(status, code):
    def opener(request, **_kwargs):
        raise HTTPError(request.full_url, status, "not exposed to UI", {}, None)

    with pytest.raises(HibpError) as error:
        HibpClient(opener=opener).check_email(TEST_EMAIL, API_KEY)

    assert error.value.code == code
    assert TEST_EMAIL not in str(error.value)


def test_invalid_email_key_malformed_response_and_network_failure_are_handled():
    with pytest.raises(HibpError) as invalid_email:
        HibpClient(opener=lambda *_args, **_kwargs: pytest.fail("unexpected request")).check_email(
            "not an email", API_KEY
        )
    assert invalid_email.value.code == "invalid_email"

    with pytest.raises(HibpError) as invalid_key:
        HibpClient(opener=lambda *_args, **_kwargs: pytest.fail("unexpected request")).check_email(
            TEST_EMAIL, "not-a-real-key"
        )
    assert invalid_key.value.code == "invalid_key_format"

    malformed = _client_for(200, b"not-json")
    with pytest.raises(HibpError) as invalid_response:
        malformed.check_email(TEST_EMAIL, API_KEY)
    assert invalid_response.value.code == "invalid_response"

    def offline_opener(*_args, **_kwargs):
        raise URLError("private network error")

    with pytest.raises(HibpError) as offline:
        HibpClient(opener=offline_opener).check_email(TEST_EMAIL, API_KEY)
    assert offline.value.code == "network_error"
    assert TEST_EMAIL not in str(offline.value)


def test_hibp_client_logs_neither_email_nor_password(caplog):
    _client_for(404, None).check_email(TEST_EMAIL, API_KEY)

    assert TEST_EMAIL not in caplog.text
    assert "generated-password-secret" not in caplog.text


def test_subscription_request_contains_no_email_or_password():
    requests = []
    until = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    client = _client_for(
        200,
        {
            "SubscriptionName": "Pro 1",
            "IncludesKAnon": True,
            "SubscribedUntil": until,
        },
        requests,
    )
    client.verify_subscription(API_KEY)

    assert requests[0].full_url == f"{HIBP_API_BASE}/subscription/status"
    assert TEST_EMAIL not in requests[0].full_url
    assert "generated-password-secret" not in requests[0].full_url

