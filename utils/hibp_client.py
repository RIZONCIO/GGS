"""Explicit, privacy-preserving HIBP k-anonymity email breach lookups."""

from __future__ import annotations

import hashlib
import json
import re
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable


HIBP_API_BASE = "https://haveibeenpwned.com/api/v3"
HIBP_USER_AGENT = "FortiCore Sentinel/1.0 Beta (local desktop application)"
HIBP_API_KEY_PATTERN = re.compile(r"^[A-Fa-f0-9]{32}$")
_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_KEYRING_SERVICE = "FortiCore Sentinel HIBP"
_KEYRING_USERNAME = "hibp-api-key"


class HibpError(Exception):
    """Safe-to-display HIBP failure without response bodies or identifiers."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class CredentialStoreUnavailable(RuntimeError):
    """The operating-system credential store is missing or unsafe."""


class HibpCredentialStore:
    """Store the HIBP key only in a usable native OS keyring."""

    def __init__(self, keyring_module=None):
        if keyring_module is None:
            try:
                import keyring as keyring_module
            except ImportError as error:
                raise CredentialStoreUnavailable(
                    "O cofre seguro do sistema operacional não está disponível."
                ) from error
        self._keyring = keyring_module

    def _require_secure_backend(self):
        try:
            backend = self._keyring.get_keyring()
            priority = backend.priority
        except Exception as error:
            raise CredentialStoreUnavailable(
                "Não foi possível acessar o cofre seguro do sistema operacional."
            ) from error
        if not isinstance(priority, (int, float)) or priority <= 0:
            raise CredentialStoreUnavailable(
                "Nenhum cofre seguro compatível está disponível; a chave não será "
                "salva em texto simples."
            )

    def available(self) -> bool:
        try:
            self._require_secure_backend()
        except CredentialStoreUnavailable:
            return False
        return True

    def save(self, api_key: str) -> None:
        if not HIBP_API_KEY_PATTERN.fullmatch(api_key):
            raise HibpError("invalid_key_format", "A chave HIBP deve ter 32 caracteres hexadecimais.")
        self._require_secure_backend()
        try:
            self._keyring.set_password(_KEYRING_SERVICE, _KEYRING_USERNAME, api_key)
        except Exception as error:
            raise CredentialStoreUnavailable(
                "Não foi possível salvar a chave no cofre seguro do sistema."
            ) from error

    def get(self) -> str | None:
        self._require_secure_backend()
        try:
            return self._keyring.get_password(_KEYRING_SERVICE, _KEYRING_USERNAME)
        except Exception as error:
            raise CredentialStoreUnavailable(
                "Não foi possível ler a chave do cofre seguro do sistema."
            ) from error

    def delete(self) -> None:
        self._require_secure_backend()
        try:
            self._keyring.delete_password(_KEYRING_SERVICE, _KEYRING_USERNAME)
        except self._keyring.errors.PasswordDeleteError:
            return
        except Exception as error:
            raise CredentialStoreUnavailable(
                "Não foi possível remover a chave do cofre seguro do sistema."
            ) from error


@dataclass(frozen=True)
class HibpSubscription:
    name: str
    includes_k_anon: bool
    subscribed_until: str


@dataclass(frozen=True)
class HibpBreachResult:
    breach_names: tuple[str, ...]
    checked_at: datetime


class HibpClient:
    """Use only the HIBP hash-range email endpoint; never send full addresses."""

    def __init__(
        self,
        opener: Callable[..., Any] | None = None,
        timeout: float = 15,
    ):
        self._opener = opener or urllib.request.urlopen
        self.timeout = timeout

    @staticmethod
    def validate_email(email: str) -> str:
        normalized = str(email or "").strip().lower()
        if len(normalized) > 254 or not _EMAIL_PATTERN.fullmatch(normalized):
            raise HibpError("invalid_email", "Informe um endereço de e-mail válido.")
        return normalized

    @staticmethod
    def validate_api_key(api_key: str) -> str:
        if not HIBP_API_KEY_PATTERN.fullmatch(str(api_key or "")):
            raise HibpError(
                "invalid_key_format",
                "A chave HIBP deve ter 32 caracteres hexadecimais.",
            )
        return api_key

    def _request_json(self, path: str, api_key: str):
        request = urllib.request.Request(
            f"{HIBP_API_BASE}/{path}",
            headers={
                "hibp-api-key": api_key,
                "user-agent": HIBP_USER_AGENT,
                "accept": "application/json",
            },
        )
        try:
            with self._opener(
                request,
                timeout=self.timeout,
                context=ssl.create_default_context(),
            ) as response:
                status = response.status
                body = response.read(2_000_000)
        except urllib.error.HTTPError as error:
            status = error.code
            error.close()
            body = b""
        except (urllib.error.URLError, TimeoutError, OSError, ssl.SSLError) as error:
            raise HibpError(
                "network_error",
                "O HIBP está indisponível ou a conexão segura falhou.",
            ) from error

        if status == 401:
            raise HibpError("unauthorized", "O HIBP rejeitou a chave de API.")
        if status == 403:
            raise HibpError(
                "plan_unavailable",
                "O HIBP não autorizou este recurso para o plano ou chave informados.",
            )
        if status == 429:
            raise HibpError(
                "rate_limited",
                "O HIBP limitou as consultas. Aguarde antes de tentar novamente.",
            )
        if status >= 500:
            raise HibpError(
                "service_unavailable", "O serviço HIBP está temporariamente indisponível."
            )
        if status not in (200, 404):
            raise HibpError(
                "http_error", f"O HIBP respondeu com o estado HTTP {status}."
            )
        if status == 404:
            return status, None
        try:
            return status, json.loads(body)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise HibpError(
                "invalid_response", "O HIBP retornou uma resposta inválida."
            ) from error

    def verify_subscription(self, api_key: str) -> HibpSubscription:
        api_key = self.validate_api_key(api_key)
        _status, data = self._request_json("subscription/status", api_key)
        if not isinstance(data, dict):
            raise HibpError(
                "invalid_subscription", "O HIBP não retornou os dados do plano."
            )
        if data.get("IncludesKAnon") is not True:
            raise HibpError(
                "plan_unavailable",
                "O plano HIBP informado não inclui busca de e-mail por k-anonymity "
                "(recurso Pro ou superior).",
            )
        name = data.get("SubscriptionName")
        subscribed_until = data.get("SubscribedUntil")
        if not isinstance(name, str) or not isinstance(subscribed_until, str):
            raise HibpError(
                "invalid_subscription", "O HIBP retornou dados incompletos do plano."
            )
        try:
            expiry = datetime.fromisoformat(subscribed_until.replace("Z", "+00:00"))
        except ValueError as error:
            raise HibpError(
                "invalid_subscription", "O HIBP retornou a validade do plano em formato inválido."
            ) from error
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        if expiry <= datetime.now(timezone.utc):
            raise HibpError("subscription_expired", "A assinatura HIBP está expirada.")
        return HibpSubscription(name, True, subscribed_until)

    def check_email(self, email: str, api_key: str) -> HibpBreachResult:
        normalized_email = self.validate_email(email)
        api_key = self.validate_api_key(api_key)
        email_hash = hashlib.sha1(normalized_email.encode("utf-8")).hexdigest().upper()
        prefix, expected_suffix = email_hash[:6], email_hash[6:]
        status, data = self._request_json(
            f"breachedAccount/range/{prefix}", api_key
        )
        names = []
        if status == 200:
            if not isinstance(data, list):
                raise HibpError(
                    "invalid_response", "O HIBP retornou uma lista de resultados inválida."
                )
            for record in data:
                if not isinstance(record, dict):
                    continue
                suffix = record.get("hashSuffix", record.get("HashSuffix"))
                if (
                    not isinstance(suffix, str)
                    or not suffix.upper() == expected_suffix
                ):
                    continue
                websites = record.get("websites", record.get("Websites", []))
                if not isinstance(websites, list) or not all(
                    isinstance(name, str) for name in websites
                ):
                    raise HibpError(
                        "invalid_response", "O HIBP retornou detalhes de exposição inválidos."
                    )
                names.extend(websites)
                break
        return HibpBreachResult(
            breach_names=tuple(names),
            checked_at=datetime.now(timezone.utc),
        )
