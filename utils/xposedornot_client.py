"""Explicit, privacy-preserving XposedOrNot email breach lookups."""

from __future__ import annotations

import json
import re
import ssl
import urllib.parse
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable


XON_API_BASE = "https://api.xposedornot.com"
XON_USER_AGENT = "FortiCore Sentinel/1.0 Beta"
_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class XonError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class XonBreachResult:
    breach_names: tuple[str, ...]
    checked_at: datetime


class XposedOrNotClient:
    def __init__(self, opener: Callable[..., Any] | None = None, timeout: float = 15):
        self._opener = opener or urllib.request.urlopen
        self.timeout = timeout
        self._last_retry_after = None

    @staticmethod
    def validate_email(email: str) -> str:
        normalized = str(email or "").strip().lower()
        if len(normalized) > 254 or not _EMAIL_PATTERN.fullmatch(normalized):
            raise XonError("invalid_email", "Informe um endereço de e-mail válido.")
        return normalized

    def check_email(self, email: str) -> XonBreachResult:
        normalized = self.validate_email(email)
        quoted_email = urllib.parse.quote(normalized, safe="@.")
        url = f"{XON_API_BASE}/v1/check-email/{quoted_email}"
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": XON_USER_AGENT,
                "Accept": "application/json",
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
                retry_after = response.headers.get("Retry-After")
        except urllib.error.HTTPError as error:
            status = error.code
            retry_after = error.headers.get("Retry-After") if error.headers else None
            body = b""
            error.close()
        except (urllib.error.URLError, TimeoutError, OSError, ssl.SSLError) as error:
            raise XonError(
                "network_error",
                "O XposedOrNot está temporariamente indisponível. Verifique a conexão.",
            ) from error

        self._last_retry_after = retry_after
        if status == 429:
            suffix = (
                f" Aguarde {retry_after} antes de tentar novamente."
                if retry_after
                else " Aguarde o limite ser redefinido antes de tentar novamente."
            )
            raise XonError("rate_limited", "Limite de consultas atingido." + suffix)
        if status == 400:
            raise XonError("invalid_email", "O XposedOrNot informou que o endereço é inválido.")
        if status >= 500:
            raise XonError(
                "service_unavailable",
                "O serviço XposedOrNot está temporariamente indisponível.",
            )
        if status not in (200, 404):
            raise XonError(
                "http_error",
                f"O XposedOrNot respondeu com o estado HTTP {status}.",
            )
        if status == 404:
            return XonBreachResult((), datetime.now(timezone.utc))
        try:
            data = json.loads(body)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise XonError(
                "invalid_response",
                "O XposedOrNot retornou uma resposta JSON inválida.",
            ) from error
        if not isinstance(data, dict):
            raise XonError(
                "invalid_response",
                "O XposedOrNot retornou uma resposta inesperada.",
            )
        if str(data.get("Error", "")).lower() in {"not found", "not_found"}:
            return XonBreachResult((), datetime.now(timezone.utc))
        breaches = data.get("breaches")
        if not isinstance(breaches, list):
            raise XonError(
                "invalid_response",
                "O XposedOrNot retornou dados de vazamentos inesperados.",
            )
        names = []
        for group in breaches:
            if not isinstance(group, list):
                raise XonError(
                    "invalid_response",
                    "O XposedOrNot retornou uma lista de vazamentos inesperada.",
                )
            names.extend(name for name in group if isinstance(name, str) and name)
        return XonBreachResult(tuple(dict.fromkeys(names)), datetime.now(timezone.utc))
