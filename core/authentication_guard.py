"""Central authentication guard: rate limits, CAPTCHA, PoW and recovery."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass
from typing import Callable, Optional

from core.security_state import CorruptSecurityState, SecurityState


@dataclass
class AuthenticationStatus:
    allowed: bool
    remaining_attempts: int
    consecutive_failures: int
    captcha_required: bool
    captcha_question: Optional[str]
    pow_difficulty: int
    pow_challenge: Optional[str]
    lock_remaining: int
    recovery_required: bool
    fail_closed: bool
    message: str = ""


class AuthenticationGuard:
    MAX_ATTEMPTS = 5
    FIRST_LOCK_SECONDS = 300
    SECOND_LOCK_SECONDS = 86400

    def __init__(
        self,
        vault_directory: str,
        password_verifier: Callable[[str], bool],
        totp_verifier: Callable[[str, bool], bool],
        now: Optional[Callable[[], float]] = None,
    ):
        self.state = SecurityState(vault_directory, now=now)
        self.password_verifier = password_verifier
        self.totp_verifier = totp_verifier

    def status(self) -> AuthenticationStatus:
        if not self.state.integrity_valid:
            return AuthenticationStatus(
                False, 0, 0, False, None, 12, None, 0, False, True,
                "O estado de segurança não pôde ser validado.",
            )
        now = float(self.state.now())
        fail_closed_until = float(self.state.data.get("fail_closed_until", 0) or 0)
        lock_until = float(self.state.data.get("lock_until", 0) or 0)
        if now < fail_closed_until:
            return AuthenticationStatus(
                False, 0, int(self.state.data["consecutive_failures"]),
                bool(self.state.data["captcha_required"]),
                self._captcha_question(), int(self.state.data["pow_difficulty"]),
                self.state.data.get("pow_challenge"),
                int(max(0, fail_closed_until - now)),
                bool(self.state.data["recovery_required"]), True,
                "A autenticação está bloqueada devido a uma inconsistência no relógio.",
            )
        if now < lock_until:
            return AuthenticationStatus(
                False, 0, int(self.state.data["consecutive_failures"]),
                bool(self.state.data["captcha_required"]),
                self._captcha_question(), int(self.state.data["pow_difficulty"]),
                self.state.data.get("pow_challenge"),
                int(max(0, lock_until - now)),
                bool(self.state.data["recovery_required"]), False,
                "A autenticação está temporariamente bloqueada.",
            )
        failures = int(self.state.data["consecutive_failures"])
        return AuthenticationStatus(
            True,
            max(0, self.MAX_ATTEMPTS - failures),
            failures,
            bool(self.state.data["captcha_required"]),
            self._captcha_question(),
            int(self.state.data["pow_difficulty"]),
            self.state.data.get("pow_challenge"),
            0,
            bool(self.state.data["recovery_required"]),
            False,
        )

    def _captcha_question(self) -> Optional[str]:
        challenge = self.state.data.get("captcha_challenge")
        if challenge:
            try:
                payload = dict(challenge)
                return payload.get("question")
            except Exception:
                return None
        return None

    def ensure_captcha(self) -> Optional[str]:
        now = float(self.state.now())
        if int(self.state.data["consecutive_failures"]) < 3:
            return None
        self.state.data["captcha_required"] = True
        challenge = self.state.data.get("captcha_challenge")
        expires = float(self.state.data.get("captcha_expires", 0) or 0)
        if challenge and now < expires:
            return challenge["question"]
        left = secrets.randbelow(8) + 1
        right = secrets.randbelow(8) + 1
        challenge = {
            "id": secrets.token_hex(16),
            "question": f"Quanto é {left} + {right}?",
            "answer": str(left + right),
        }
        self.state.data["captcha_challenge"] = challenge
        self.state.data["captcha_answer"] = challenge["answer"]
        self.state.data["captcha_attempts"] = 0
        self.state.data["captcha_expires"] = now + 300
        self.state.save()
        return challenge["question"]

    def verify_captcha(self, answer: str) -> bool:
        now = float(self.state.now())
        challenge = self.state.data.get("captcha_challenge")
        if not challenge or now >= float(self.state.data.get("captcha_expires", 0) or 0):
            return False
        if int(self.state.data.get("captcha_attempts", 0)) >= 5:
            return False
        self.state.data["captcha_attempts"] = int(self.state.data.get("captcha_attempts", 0)) + 1
        expected = str(self.state.data.get("captcha_answer", "")).strip()
        valid = hmac.compare_digest(expected, str(answer).strip())
        if valid:
            challenge_id = challenge["id"]
            self.state.data["captcha_challenge"] = None
            self.state.data["captcha_answer"] = None
            self.state.data["captcha_attempts"] = 0
            self.state.data["captcha_expires"] = 0
            self.state.data["captcha_required"] = False
        self.state.save()
        return valid

    def generate_pow(self) -> tuple[str, int]:
        now = float(self.state.now())
        failures = int(self.state.data["consecutive_failures"])
        difficulty = min(20, max(12, 12 + failures))
        self.state.data["pow_difficulty"] = difficulty
        challenge = secrets.token_hex(16)
        self.state.data["pow_challenge"] = challenge
        self.state.data["pow_exp"] = now + 600
        self.state.data["pow_consumed"] = None
        self.state.save()
        return challenge, difficulty

    def verify_pow(self, challenge: str, nonce: str) -> bool:
        now = float(self.state.now())
        expected = self.state.data.get("pow_challenge")
        if not expected or not hmac.compare_digest(str(expected), str(challenge)):
            return False
        if now >= float(self.state.data.get("pow_exp", 0) or 0):
            return False
        if self.state.data.get("pow_consumed") == challenge:
            return False
        difficulty = int(self.state.data["pow_difficulty"])
        digest = hashlib.sha256(f"{challenge}:{nonce}".encode("utf-8")).digest()
        if digest[:difficulty // 8].hex() != "0" * (difficulty // 8 * 2):
            return False
        if difficulty % 8 and digest[difficulty // 8] >> (8 - difficulty % 8) != 0:
            return False
        self.state.data["pow_consumed"] = challenge
        self.state.save()
        return True

    def verify_password(self, password: str) -> bool:
        status = self.status()
        if not status.allowed:
            return False
        if status.captcha_required:
            if not self.state.data.get("captcha_challenge"):
                self.ensure_captcha()
            if not self.state.data.get("captcha_challenge") is None:
                raise ValueError("Resolva o CAPTCHA antes da próxima tentativa.")

        verified = bool(self.password_verifier(password))
        if verified:
            self.reset_after_success()
            return True
        self._record_failure()
        return False

    def verify_totp(self, code: str) -> bool:
        return bool(self.totp_verifier(code, False))

    def verify_complete(self, password: str, totp_code: Optional[str] = None) -> bool:
        status = self.status()
        if not status.allowed:
            return False
        # TOTP is intentionally validated separately by AuthenticationService,
        # which preserves the existing TOTP configuration behavior.
        if not self.verify_password(password):
            return False
        if totp_code is not None and not self.verify_totp(totp_code):
            # Password success must not reset a sequence if TOTP fails.
            # The password itself does not authenticate the session.
            return False
        self.reset_after_success()
        return True

    def _record_failure(self) -> None:
        failures = int(self.state.data["consecutive_failures"]) + 1
        self.state.data["consecutive_failures"] = failures
        stage = int(self.state.data["stage"])
        now = float(self.state.now())
        self.state.add_audit(
            "authentication_failed",
            {"stage": stage, "consecutive_failures": failures},
        )
        if failures >= 3:
            self.state.data["captcha_required"] = True
            self.ensure_captcha()
        if stage == 1 and failures >= self.MAX_ATTEMPTS:
            self.state.data["lock_until"] = now + self.FIRST_LOCK_SECONDS
            self.state.data["stage"] = 2
            self.state.data["consecutive_failures"] = 0
            self.state.add_audit("lockout_started", {"duration_seconds": 300})
        elif stage == 2 and failures >= self.MAX_ATTEMPTS:
            self.state.data["lock_until"] = now + self.SECOND_LOCK_SECONDS
            self.state.data["stage"] = 3
            self.state.data["consecutive_failures"] = 0
            self.state.data["captcha_required"] = True
            self.state.add_audit("lockout_started", {"duration_seconds": 86400})
        elif stage == 3 and failures >= self.MAX_ATTEMPTS:
            self.state.data["recovery_required"] = True
            self.state.data["consecutive_failures"] = 0
            self.state.data["lock_until"] = 0
            self.state.add_audit("recovery_required")
        self.state.save()

    def reset_after_success(self) -> None:
        self.state.data["consecutive_failures"] = 0
        self.state.data["stage"] = 1
        self.state.data["lock_until"] = 0
        self.state.data["captcha_required"] = False
        self.state.data["captcha_challenge"] = None
        self.state.data["captcha_answer"] = None
        self.state.data["captcha_attempts"] = 0
        self.state.data["captcha_expires"] = 0
        self.state.data["pow_difficulty"] = 12
        self.state.data["pow_challenge"] = None
        self.state.data["pow_exp"] = 0
        self.state.data["pow_consumed"] = None
        self.state.data["recovery_required"] = False
        self.state.add_audit("authentication_succeeded")
        self.state.save()

    def generate_recovery_key(self) -> str:
        key = secrets.token_hex(32)
        salt = secrets.token_bytes(16)
        verifier = hashlib.pbkdf2_hmac(
            "sha256", key.encode("ascii"), salt, 600_000
        ).hex()
        self.state.data["recovery_salt"] = salt.hex()
        self.state.data["recovery_verifier"] = verifier
        self.state.data["recovery_consumed"] = False
        self.state.add_audit("recovery_key_registered")
        self.state.save()
        return key

    def recovery_key_status(self) -> str:
        if self.state.data.get("recovery_verifier") and self.state.data.get("recovery_salt"):
            return "configured"
        return "missing"

    def recover(self, key: str) -> bool:
        if not self.state.data["recovery_required"]:
            return False
        if self.state.data.get("recovery_consumed"):
            return False
        salt_hex = self.state.data.get("recovery_salt")
        expected = self.state.data.get("recovery_verifier")
        if not salt_hex or not expected:
            return False
        try:
            candidate = hashlib.pbkdf2_hmac(
                "sha256",
                str(key).strip().encode("ascii"),
                bytes.fromhex(salt_hex),
                600_000,
            ).hex()
        except (UnicodeEncodeError, ValueError):
            return False
        if not hmac.compare_digest(candidate, expected):
            self.state.add_audit("recovery_key_rejected")
            self.state.save()
            return False
        self.state.data["recovery_consumed"] = True
        self.state.data["recovery_required"] = False
        self.state.data["consecutive_failures"] = 0
        self.state.data["stage"] = 1
        self.state.data["lock_until"] = 0
        self.state.data["captcha_required"] = False
        self.state.data["captcha_challenge"] = None
        self.state.data["pow_difficulty"] = 12
        self.state.data["pow_challenge"] = None
        self.state.add_audit("recovery_key_accepted")
        self.state.save()
        return True
