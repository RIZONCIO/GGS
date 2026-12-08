import json
from urllib.error import HTTPError, URLError

import pytest

from utils.xposedornot_client import XposedOrNotClient, XonError


TEST_EMAIL = "account@integration-tests.example"


class FakeResponse:
    status = 200

    def __init__(self, payload, headers=None):
        self._body = json.dumps(payload).encode("utf-8")
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, _limit):
        return self._body


class RawResponse(FakeResponse):
    def __init__(self, body):
        self.status = 200
        self._body = body
        self.headers = {}


def test_no_breach_is_distinct_from_connection_failure():
    client = XposedOrNotClient(
        opener=lambda *_args, **_kwargs: FakeResponse(
            {"Error": "Not found", "email": None}
        )
    )
    result = client.check_email(TEST_EMAIL)
    assert result.breach_names == ()


def test_breach_names_are_returned_without_inventing_metadata():
    client = XposedOrNotClient(
        opener=lambda *_args, **_kwargs: FakeResponse(
            {"breaches": [["Sample One", "Sample Two"]], "status": "success"}
        )
    )
    result = client.check_email(TEST_EMAIL)
    assert result.breach_names == ("Sample One", "Sample Two")


@pytest.mark.parametrize(
    ("status", "code"),
    [(400, "invalid_email"), (429, "rate_limited"), (500, "service_unavailable")],
)
def test_http_failures_are_distinct(status, code):
    def opener(request, **_kwargs):
        raise HTTPError(request.full_url, status, "hidden", {"Retry-After": "30"}, None)

    with pytest.raises(XonError) as error:
        XposedOrNotClient(opener=opener).check_email(TEST_EMAIL)
    assert error.value.code == code
    assert TEST_EMAIL not in str(error.value)


def test_invalid_response_timeout_and_connection_are_safe():
    malformed = XposedOrNotClient(
        opener=lambda *_args, **_kwargs: RawResponse(b"not-json")
    )
    with pytest.raises(XonError) as error:
        malformed.check_email(TEST_EMAIL)
    assert error.value.code == "invalid_response"

    offline = XposedOrNotClient(
        opener=lambda *_args, **_kwargs: (_ for _ in ()).throw(
            URLError("network detail")
        )
    )
    with pytest.raises(XonError) as error:
        offline.check_email(TEST_EMAIL)
    assert error.value.code == "network_error"
