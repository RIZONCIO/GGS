import os
from unittest.mock import patch

import pytest

from core.authentication_guard import AuthenticationGuard
from core.security_state import CorruptSecurityState


def make_guard(tmp_path, password="correct-password", totp_ok=True):
    clock = {"now": 1_700_000_000.0}
    guard = AuthenticationGuard(
        str(tmp_path),
        lambda value: value == password,
        lambda code, activate=False: totp_ok,
        now=lambda: clock["now"],
    )
    return guard, clock


def test_captcha_pow_lockout_persistence_and_recovery(tmp_path):
    guard, clock = make_guard(tmp_path)

    assert not guard.verify_password("wrong")
    assert not guard.status().captcha_required
    assert not guard.verify_password("wrong")
    assert not guard.verify_password("wrong")
    assert guard.status().captcha_required

    question = guard.ensure_captcha()
    assert question
    assert not guard.verify_captcha("999")
    answer = guard.state.data["captcha_answer"]
    assert guard.verify_captcha(answer)

    challenge, difficulty = guard.generate_pow()
    assert difficulty >= 12
    assert not guard.verify_pow(challenge, "wrong")

    for _ in range(2):
        try:
            guard.verify_password("wrong")
        except ValueError:
            guard.ensure_captcha()
            answer = guard.state.data["captcha_answer"]
            assert guard.verify_captcha(answer)
            assert not guard.verify_password("wrong")
    assert guard.status().lock_remaining == 300

    restarted = AuthenticationGuard(
        str(tmp_path),
        lambda value: False,
        lambda code, activate=False: True,
        now=lambda: clock["now"],
    )
    assert restarted.status().lock_remaining == 300

    clock["now"] += 301
    assert restarted.status().allowed
    restarted.state.data["captcha_required"] = False
    restarted.state.data["captcha_challenge"] = None
    restarted.state.save()
    for _ in range(5):
        restarted.state.data["captcha_required"] = False
        restarted.state.data["captcha_challenge"] = None
        restarted.state.save()
        assert not restarted.verify_password("wrong")
    assert restarted.status().lock_remaining == 86400

    clock["now"] += 86401
    restarted.state.data["captcha_required"] = False
    restarted.state.data["captcha_challenge"] = None
    restarted.state.save()
    for _ in range(5):
        restarted.state.data["captcha_required"] = False
        restarted.state.data["captcha_challenge"] = None
        restarted.state.save()
        assert not restarted.verify_password("wrong")
    assert restarted.status().recovery_required

    key = restarted.generate_recovery_key()
    assert not restarted.recover("wrong")
    assert restarted.recover(key)


def test_recovery_accept_reject_and_consume(tmp_path):
    guard, clock = make_guard(tmp_path)
    guard.state.data["recovery_required"] = True
    guard.state.save()

    key = guard.generate_recovery_key()
    assert not guard.recover("invalid")
    assert guard.recover(key)
    assert not guard.recover(key)
    assert guard.status().allowed


def test_success_resets_sequence_without_erasing_audit(tmp_path):
    guard, _ = make_guard(tmp_path)
    guard.verify_password("wrong")
    assert guard.verify_password("correct-password")
    status = guard.status()
    assert status.allowed
    assert status.remaining_attempts == 5
    assert status.consecutive_failures == 0
    assert any(item["event"] == "authentication_succeeded"
               for item in guard.state.data["audit"])


def test_tampered_state_is_fail_closed(tmp_path):
    guard, _ = make_guard(tmp_path)
    guard.verify_password("wrong")
    state_path = guard.state.state_path
    data = state_path.read_text(encoding="utf-8")
    state_path.write_text(data.replace("consecutive_failures", "tampered_field", 1),
                          encoding="utf-8")

    restarted = AuthenticationGuard(
        str(tmp_path),
        lambda value: True,
        lambda code, activate=False: True,
    )
    assert restarted.status().fail_closed
