import os
import pyotp
import pytest
from unittest.mock import patch, MagicMock
import assets.autenticacao_2fa as auth_2fa


@pytest.fixture
def temp_auth_dir(tmp_path):
    vault_dir = tmp_path / "temp_auth_cofre"
    vault_dir.mkdir()
    return str(vault_dir)


def test_totp_secret_persistence_with_newlines(temp_auth_dir):
    """Testa que chave com quebras de linha ou espaços (\r\n, \n) é lida e validada sem erro de Base32."""
    secret = pyotp.random_base32()
    secret_file = os.path.join(temp_auth_dir, "chave_2fa.txt")
    
    # Escrever chave com \r\n e espaços
    with open(secret_file, "w", encoding="utf-8") as f:
        f.write(f"  {secret}  \r\n")

    with patch("assets.autenticacao_2fa.pasta_cofre", temp_auth_dir), \
         patch("assets.autenticacao_2fa.ARQUIVO_CHAVE", secret_file), \
         patch("assets.autenticacao_2fa.is_primeira_configuracao", return_value=False):
        
        obtained = auth_2fa.gerar_ou_obter_chave()
        assert obtained == secret

        # Testar que pyotp consegue gerar e verificar com a chave limpa
        totp = pyotp.TOTP(obtained)
        code = totp.now()
        assert totp.verify(code) is True


def test_missing_totp_key_on_configured_vault(temp_auth_dir):
    """Testa que chave ausente em cofre já configurado não é regenerada aleatoriamente em silêncio."""
    secret_file = os.path.join(temp_auth_dir, "chave_2fa.txt")

    with patch("assets.autenticacao_2fa.pasta_cofre", temp_auth_dir), \
         patch("assets.autenticacao_2fa.ARQUIVO_CHAVE", secret_file), \
         patch("assets.autenticacao_2fa.is_primeira_configuracao", return_value=False):
        
        with pytest.raises(FileNotFoundError):
            auth_2fa.gerar_ou_obter_chave()
        assert not os.path.exists(secret_file)


def test_corrupted_totp_key_on_configured_vault(temp_auth_dir):
    """Testa que chave com caracteres não-base32 em cofre configurado é detectada e tratada."""
    secret_file = os.path.join(temp_auth_dir, "chave_2fa.txt")
    with open(secret_file, "w", encoding="utf-8") as f:
        f.write("INVALID!BASE32!SECRET!890")

    with patch("assets.autenticacao_2fa.pasta_cofre", temp_auth_dir), \
         patch("assets.autenticacao_2fa.ARQUIVO_CHAVE", secret_file), \
         patch("assets.autenticacao_2fa.is_primeira_configuracao", return_value=False):
        
        with pytest.raises(ValueError):
            auth_2fa.gerar_ou_obter_chave()


def test_totp_code_sanitization_and_verification():
    """Testa que códigos com espaços (ex: '123 456') são sanitizados e validados."""
    secret = pyotp.random_base32()
    totp = pyotp.TOTP(secret)
    valid_code = totp.now()
    formatted_code = f" {valid_code[:3]} {valid_code[3:]} "

    # Sanitização manual de entrada
    codigo_limpo = "".join(c for c in formatted_code if c.isdigit())
    assert codigo_limpo == valid_code
    assert totp.verify(codigo_limpo, valid_window=1) is True

    # Código inválido é rejeitado
    assert totp.verify("000000", valid_window=1) is False


def test_session_management():
    """Testa o ciclo de vida das variáveis de sessão (SESSAO_ATIVA) e encerrar_sessao()."""
    auth_2fa.encerrar_sessao()
    assert auth_2fa.SESSAO_ATIVA is False

    # Simular sessão autenticada
    auth_2fa.SESSAO_ATIVA = True
    assert auth_2fa.verificar_2fa_gui() is True
    assert auth_2fa.verificar_apenas_2fa() is True

    # Encerrar sessão (ao trancar cofre)
    auth_2fa.encerrar_sessao()
    assert auth_2fa.SESSAO_ATIVA is False
