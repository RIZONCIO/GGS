"""Persistent integrity-protected authentication security state."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import tempfile
import time
from pathlib import Path
from typing import Callable, Dict, Optional


class CorruptSecurityState(ValueError):
    pass


class SecurityState:
    STATE_NAME = "authentication_security.json"
    KEY_NAME = ".authentication_security.key"

    def __init__(self, vault_directory: str, now: Optional[Callable[[], float]] = None):
        self.directory = Path(vault_directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.state_path = self.directory / self.STATE_NAME
        self.key_path = self.directory / self.KEY_NAME
        self.now = now or time.time
        self._lock_until = 0.0
        self._fail_closed_until = 0.0
        self.data = self._default_data()
        self.integrity_valid = True
        self._load()

    def _default_data(self) -> Dict:
        return {
            "version": 1,
            "consecutive_failures": 0,
            "stage": 1,
            "lock_until": 0,
            "fail_closed_until": 0,
            "captcha_required": False,
            "captcha_challenge": None,
            "captcha_answer": None,
            "captcha_attempts": 0,
            "captcha_expires": 0,
            "pow_difficulty": 12,
            "pow_challenge": None,
            "pow_exp": 0,
            "pow_consumed": None,
            "recovery_required": False,
            "recovery_verifier": None,
            "recovery_salt": None,
            "recovery_consumed": False,
            "last_seen_wall": 0,
            "audit": [],
        }

    def _get_key(self, create: bool = True) -> bytes:
        if self.key_path.exists():
            key = self.key_path.read_bytes()
            if len(key) < 32:
                raise CorruptSecurityState("A chave de integridade do estado está corrompida.")
            return key
        if not create:
            raise CorruptSecurityState("A chave de integridade do estado está ausente.")
        key = secrets.token_bytes(32)
        fd, temp_name = tempfile.mkstemp(
            prefix=".authentication_security-", suffix=".tmp", dir=str(self.directory)
        )
        try:
            with os.fdopen(fd, "wb") as file:
                file.write(key)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temp_name, str(self.key_path))
            if os.name == "nt":
                os.system(f'attrib +H "{self.key_path}"')
            else:
                os.chmod(str(self.key_path), 0o600)
        except Exception:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise
        return key

    def _canonical_payload(self, payload: Dict) -> bytes:
        return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

    def _load(self) -> None:
        if not self.state_path.exists():
            self.integrity_valid = True
            self._save(initial=True)
            return
        try:
            raw = self.state_path.read_text(encoding="utf-8")
            envelope = json.loads(raw)
            if not isinstance(envelope, dict) or set(envelope) != {"payload", "hmac"}:
                raise CorruptSecurityState("Envelope de estado inválido.")
            payload = envelope["payload"]
            digest = envelope["hmac"]
            if not isinstance(payload, dict) or not isinstance(digest, str):
                raise CorruptSecurityState("Estrutura de estado inválida.")
            key = self._get_key(create=False)
            expected = hmac.new(key, self._canonical_payload(payload), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(expected, digest):
                raise CorruptSecurityState("Assinatura do estado inválida.")
            merged = self._default_data()
            merged.update(payload)
            self.data = merged
            now = float(self.now())
            last_seen = float(self.data.get("last_seen_wall", 0) or 0)
            if last_seen and now < last_seen - 300:
                self.data["fail_closed_until"] = max(
                    float(self.data.get("fail_closed_until", 0) or 0),
                    last_seen,
                )
            self.data["last_seen_wall"] = max(last_seen, now)
            self._lock_until = float(self.data.get("lock_until", 0) or 0)
            self._fail_closed_until = float(self.data.get("fail_closed_until", 0) or 0)
            self.integrity_valid = True
        except (OSError, json.JSONDecodeError, CorruptSecurityState, KeyError, TypeError, ValueError):
            self.integrity_valid = False
            self.data = self._default_data()
            self._lock_until = 0.0
            self._fail_closed_until = 0.0

    def _save(self, initial: bool = False) -> None:
        if not self.integrity_valid and not initial:
            raise CorruptSecurityState("Estado corrompido: gravação bloqueada para evitar sobrescrita.")
        now = float(self.now())
        self.data["last_seen_wall"] = max(float(self.data.get("last_seen_wall", 0) or 0), now)
        payload = dict(self.data)
        key = self._get_key(create=True)
        envelope = {
            "payload": payload,
            "hmac": hmac.new(key, self._canonical_payload(payload), hashlib.sha256).hexdigest(),
        }
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                dir=str(self.directory),
                prefix=".authentication_security-",
                suffix=".tmp",
                delete=False,
            ) as file:
                temp_path = file.name
                json.dump(envelope, file, ensure_ascii=False)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temp_path, str(self.state_path))
        except Exception:
            if temp_path:
                try:
                    os.unlink(temp_path)
                except OSError:
                    pass
            raise

    def save(self) -> None:
        self._save()

    def add_audit(self, event: str, details: Optional[Dict] = None) -> None:
        item = {
            "time": float(self.now()),
            "event": event,
        }
        if details:
            item["details"] = details
        self.data["audit"] = (self.data.get("audit") or [])[-499:] + [item]
