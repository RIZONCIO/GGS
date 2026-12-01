"""
Testes unitários para o manipulador de URLs seguras e hyperlinks
"""

import pytest
from unittest.mock import patch
from utils.url_handler import normalize_and_validate_url, open_safe_url, BLOCKED_SCHEMES


def test_normalize_valid_urls():
    """Testa URLs válidas com e sem prefixo de protocolo"""
    # URL sem protocolo deve receber https://
    valid, norm, err = normalize_and_validate_url("github.com")
    assert valid is True
    assert norm == "https://github.com"
    assert err is None

    # URL já com https://
    valid, norm, err = normalize_and_validate_url("https://keepass.info/download.html")
    assert valid is True
    assert norm == "https://keepass.info/download.html"
    assert err is None

    # URL com http://
    valid, norm, err = normalize_and_validate_url("http://example.com/path?arg=1#section")
    assert valid is True
    assert norm == "http://example.com/path?arg=1#section"
    assert err is None


def test_block_dangerous_schemes():
    """Testa bloqueio estrito de protocolos perigosos"""
    dangerous_urls = [
        "javascript:alert(document.cookie)",
        "JAVASCRIPT:alert(1)",
        "data:text/html;base64,PHNjcmlwdD5hbGVydCgxKTwvc2NyaXB0Pg==",
        "file:///C:/Windows/System32/cmd.exe",
        "shell:startup",
        "powershell:-ExecutionPolicy Bypass",
        "cmd:/c calc",
        "vbscript:MsgBox",
        "about:blank",
    ]

    for url in dangerous_urls:
        valid, norm, err = normalize_and_validate_url(url)
        assert valid is False, f"URL perigosa não foi bloqueada: {url}"
        assert norm is None
        assert "bloqueado por segurança" in err or "inseguro" in err


def test_empty_and_invalid_urls():
    """Testa rejeição de endereços vazios ou sem domínio"""
    for bad_url in ["", "   ", None]:
        valid, norm, err = normalize_and_validate_url(bad_url)
        assert valid is False
        assert "vazio" in err.lower()


def test_open_safe_url_execution():
    """Testa abertura com webbrowser.open apenas quando válida"""
    with patch("webbrowser.open") as mock_open:
        # URL válida abre navegador
        success = open_safe_url("https://github.com")
        assert success is True
        mock_open.assert_called_once_with("https://github.com")

    with patch("webbrowser.open") as mock_open, patch("tkinter.messagebox.showerror") as mock_err:
        # URL perigosa é bloqueada e NÃO chama webbrowser.open
        success = open_safe_url("javascript:alert(1)")
        assert success is False
        mock_open.assert_not_called()
        mock_err.assert_called_once()
