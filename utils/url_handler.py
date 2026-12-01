"""
FortiCore Sentinel - Manipulador Seguro de URLs e Hyperlinks
Valida, normaliza e abre URLs de forma segura no navegador padrão do Windows.
"""

import urllib.parse
import webbrowser
from typing import Optional, Tuple

# Esquemas e prefixos perigosos que devem ser terminantemente bloqueados
BLOCKED_SCHEMES = (
    "javascript:",
    "data:",
    "file:",
    "vbscript:",
    "about:",
    "shell:",
    "powershell:",
    "cmd:",
    "ms-msdt:",
    "search-ms:",
    "jar:",
    "ws:",
    "wss:",
)


def _show_messagebox(method: str, *args, **kwargs):
    from tkinter import messagebox

    return getattr(messagebox, method)(*args, **kwargs)


def normalize_and_validate_url(raw_url: str) -> Tuple[bool, Optional[str], Optional[str]]:
    """
    Valida e normaliza uma URL.
    
    Retorna:
        (is_valid: bool, normalized_url: Optional[str], error_message: Optional[str])
    """
    if not raw_url:
        return False, None, "Endereço URL vazio."

    url = raw_url.strip()
    if not url:
        return False, None, "Endereço URL vazio."

    url_lower = url.lower()

    # 1. Bloquear esquemas perigosos
    for blocked in BLOCKED_SCHEMES:
        if url_lower.startswith(blocked):
            return (
                False,
                None,
                f"Protocolo inseguro ou bloqueado por segurança: '{blocked}'. Apenas HTTP e HTTPS são permitidos.",
            )

    # 2. Se não possuir esquema explícito, normalizar com https://
    if not (url_lower.startswith("http://") or url_lower.startswith("https://")):
        url = "https://" + url

    # 3. Parse e validação do formato
    try:
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme not in ("http", "https"):
            return False, None, "Apenas os protocolos HTTP e HTTPS são suportados para navegação web."

        if not parsed.netloc:
            return False, None, "Endereço web inválido: domínio não identificado."

        # Reconstruir URL normalizada de forma segura
        normalized = urllib.parse.urlunsplit((
            parsed.scheme,
            parsed.netloc,
            parsed.path,
            parsed.query,
            parsed.fragment,
        ))
        return True, normalized, None

    except Exception as e:
        return False, None, f"Falha ao processar o endereço: {e}"


def open_safe_url(raw_url: str, parent_window=None) -> bool:
    """
    Abre o link no navegador padrão do sistema operacional caso seja válido e seguro.
    Exibe alerta claro se o endereço for inválido ou perigoso.
    """
    if not raw_url or not raw_url.strip():
        _show_messagebox(
            "showwarning",
            "Link Vazio",
            "Nenhum endereço informado para abrir.",
            parent=parent_window,
        )
        return False

    is_valid, normalized_url, error = normalize_and_validate_url(raw_url)

    if not is_valid:
        _show_messagebox(
            "showerror",
            "Link Inválido ou Bloqueado",
            f"Não foi possível abrir o link:\n\n{error}",
            parent=parent_window,
        )
        return False

    try:
        webbrowser.open(normalized_url)
        return True
    except Exception as e:
        _show_messagebox(
            "showerror",
            "Erro de Navegação",
            f"Erro ao abrir o navegador padrão:\n{e}",
            parent=parent_window,
        )
        return False
