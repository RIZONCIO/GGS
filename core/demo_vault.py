"""Completely isolated, in-memory demo vault data and service for tutorials.

Security guarantees:
- Never reads, writes, opens, or modifies any real KDBX file or backup.
- Never invokes KeePassManager, AuthenticationService, or disk persistence.
- Holds exclusively hardcoded, clearly labeled fictional examples in memory.
- Discarded immediately when the tutorial completes, skips, or closes.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime
from typing import Any, Dict, List, Optional
import uuid


_DEMO_TIMESTAMP = "Exemplo (Demonstração)"


def create_demo_vault_entries() -> List[Dict[str, Any]]:
    """Returns fresh copies of purely fictional vault entries for onboarding."""
    raw_entries: List[Dict[str, Any]] = [
        {
            "id": "demo-email-01",
            "title": "E-mail Pessoal (Exemplo Fictício)",
            "username": "ana.silva.demo@exemplo-ficticio.invalid",
            "password": "DemoEmail#2026!Ficticio",
            "url": "https://correio.exemplo-ficticio.invalid",
            "notes": (
                "Exemplo fictício de conta de e-mail para o tutorial. "
                "Nenhuma informação real está vinculada a este registro."
            ),
            "modified": _DEMO_TIMESTAMP,
            "custom_properties": {
                "entry_type": "login",
                "codigo_recuperacao": "DEMO-REC-0001",
            },
            "protected_properties": ["codigo_recuperacao"],
            "is_demo": True,
        },
        {
            "id": "demo-social-02",
            "title": "Rede Social Horizon (Demonstração)",
            "username": "@perfil_demo_ficticio",
            "password": "SocialDemo@9876!Exemplo",
            "url": "https://social.exemplo-ficticio.invalid",
            "notes": (
                "Conta fictícia de rede social criada apenas para demonstrar "
                "organização e visualização de credenciais."
            ),
            "modified": _DEMO_TIMESTAMP,
            "custom_properties": {
                "entry_type": "login",
                "verificacao_2_etapas": "Ativa (Exemplo)",
            },
            "protected_properties": [],
            "is_demo": True,
        },
        {
            "id": "demo-cloud-03",
            "title": "Nuvem Segura Demo (Exemplo Fictício)",
            "username": "arquivos.demo@exemplo-ficticio.invalid",
            "password": "NuvemFicticia!4567#",
            "url": "https://nuvem.exemplo-ficticio.invalid",
            "notes": (
                "Serviço de armazenamento demonstrativo fictício. "
                "Serve apenas para ilustrar o cofre durante o tutorial."
            ),
            "modified": _DEMO_TIMESTAMP,
            "custom_properties": {
                "entry_type": "document",
                "plano_demo": "Armazenamento Fictício",
            },
            "protected_properties": [],
            "is_demo": True,
        },
        {
            "id": "demo-bank-04",
            "title": "Banco Digital Aurora (Exemplo Fictício)",
            "username": "ag0001-conta-demo-000",
            "password": "BancoDemo$2026*Seguro",
            "url": "https://banco-aurora.exemplo-ficticio.invalid",
            "notes": (
                "Conta bancária inteiramente fictícia apenas para demonstração. "
                "Nunca armazena nem acessa dados financeiros reais."
            ),
            "modified": _DEMO_TIMESTAMP,
            "custom_properties": {
                "entry_type": "finance",
                "chave_seguranca": "CHAVE-FICTICIA-0000",
            },
            "protected_properties": ["chave_seguranca"],
            "is_demo": True,
        },
        {
            "id": "demo-license-05",
            "title": "Suíte Criativa Demo (Demonstração)",
            "username": "licenca.demo@exemplo-ficticio.invalid",
            "password": "LIC-DEMO-0000-1111-2222",
            "url": "https://licencas.exemplo-ficticio.invalid",
            "notes": "Exemplo fictício de chave de licença de software.",
            "modified": _DEMO_TIMESTAMP,
            "custom_properties": {
                "entry_type": "license",
                "serial": "XXXX-DEMO-0000-YYYY",
            },
            "protected_properties": ["serial"],
            "is_demo": True,
        },
        {
            "id": "demo-note-06",
            "title": "Nota de Recuperação (Exemplo Fictício)",
            "username": "anotacao-demo",
            "password": "NotaSegura#Demo2026",
            "url": "",
            "notes": (
                "Exemplo fictício de nota segura para guardar informações "
                "importantes criptografadas localmente."
            ),
            "modified": _DEMO_TIMESTAMP,
            "custom_properties": {
                "entry_type": "secure_note",
            },
            "protected_properties": [],
            "is_demo": True,
        },
    ]
    for item in raw_entries:
        item["entry_object"] = item["id"]
    return deepcopy(raw_entries)


class DemoVaultManager:
    """In-memory-only vault facade used exclusively during interactive tutorials."""

    IS_DEMO = True

    def __init__(self, entries: Optional[List[Dict[str, Any]]] = None):
        self._active = True
        self._entries: List[Dict[str, Any]] = (
            deepcopy(entries) if entries is not None else create_demo_vault_entries()
        )
        for item in self._entries:
            item.setdefault("id", f"demo-{uuid.uuid4().hex[:8]}")
            item["entry_object"] = item["id"]
            item["is_demo"] = True

    @property
    def is_active(self) -> bool:
        return self._active

    def is_database_locked(self) -> bool:
        return not self._active

    def get_all_entries(self) -> List[Dict[str, Any]]:
        if not self._active:
            return []
        return deepcopy(self._entries)

    def search_entries(self, query: str) -> List[Dict[str, Any]]:
        if not self._active:
            return []
        term = (query or "").strip().casefold()
        if not term:
            return self.get_all_entries()

        matched: List[Dict[str, Any]] = []
        for entry in self._entries:
            haystack = " ".join(
                [
                    str(entry.get("title", "")),
                    str(entry.get("username", "")),
                    str(entry.get("url", "")),
                    str(entry.get("notes", "")),
                    str(entry.get("custom_properties", {}).get("entry_type", "")),
                ]
            ).casefold()
            if term in haystack:
                matched.append(deepcopy(entry))
        return matched

    def add_entry(
        self,
        title: str,
        username: str = "",
        password: str = "",
        url: str = "",
        notes: str = "",
        custom_properties: Optional[Dict[str, Any]] = None,
        protected_properties: Optional[List[str]] = None,
    ) -> bool:
        if not self._active:
            return False
        entry_id = f"demo-{uuid.uuid4().hex[:8]}"
        clean_title = title.strip()
        if "(Exemplo" not in clean_title and "(Demonstração" not in clean_title:
            clean_title = f"{clean_title} (Demonstração)"
        props = dict(custom_properties or {"entry_type": "login"})
        props.setdefault("entry_type", "login")
        self._entries.append(
            {
                "id": entry_id,
                "entry_object": entry_id,
                "title": clean_title,
                "username": username,
                "password": password,
                "url": url,
                "notes": notes,
                "modified": f"Simulação ({datetime.now().strftime('%H:%M')})",
                "custom_properties": props,
                "protected_properties": list(protected_properties or []),
                "is_demo": True,
            }
        )
        return True

    def update_entry(
        self,
        entry_object: Any,
        title: str,
        username: str = "",
        password: str = "",
        url: str = "",
        notes: str = "",
        custom_properties: Optional[Dict[str, Any]] = None,
        protected_properties: Optional[List[str]] = None,
    ) -> bool:
        if not self._active:
            return False
        for entry in self._entries:
            if entry.get("entry_object") == entry_object or entry.get("id") == entry_object:
                entry["title"] = title.strip() or entry["title"]
                entry["username"] = username
                entry["password"] = password
                entry["url"] = url
                entry["notes"] = notes
                props = dict(custom_properties or {"entry_type": "login"})
                props.setdefault("entry_type", "login")
                entry["custom_properties"] = props
                entry["protected_properties"] = list(protected_properties or [])
                entry["modified"] = f"Editado em memória ({datetime.now().strftime('%H:%M')})"
                entry["is_demo"] = True
                return True
        return False

    def delete_entry(self, entry_object: Any) -> bool:
        if not self._active:
            return False
        before = len(self._entries)
        self._entries = [
            entry
            for entry in self._entries
            if entry.get("entry_object") != entry_object and entry.get("id") != entry_object
        ]
        return len(self._entries) < before

    def count_entries(self) -> int:
        return len(self._entries) if self._active else 0

    def discard(self) -> None:
        """Clears all temporary demo data from memory and deactivates the session."""
        for entry in self._entries:
            entry["password"] = ""
            entry["username"] = ""
            entry["notes"] = ""
        self._entries.clear()
        self._active = False

    # Hard structural guards against accidental real-persistence calls
    def open_database(self, *args, **kwargs):
        raise RuntimeError("DemoVaultManager não acessa arquivos KDBX reais.")

    def close_database(self, *args, **kwargs):
        self.discard()

    def save_database(self, *args, **kwargs):
        raise RuntimeError("DemoVaultManager não grava dados em disco.")

    def create_database(self, *args, **kwargs):
        raise RuntimeError("DemoVaultManager não cria arquivos KDBX reais.")

    def backup_database(self, *args, **kwargs):
        raise RuntimeError("DemoVaultManager não cria nem altera backups reais.")

    def restore_database(self, *args, **kwargs):
        raise RuntimeError("DemoVaultManager não restaura nem altera o cofre real.")
