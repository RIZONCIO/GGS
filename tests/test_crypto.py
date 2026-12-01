import os
import hashlib
import pytest
from unittest.mock import patch
import assets.autenticacao_2fa as auth_2fa


@pytest.fixture
def temp_crypto_dir(tmp_path):
    vault_dir = tmp_path / "temp_crypto_cofre"
    vault_dir.mkdir()
    return str(vault_dir)


def test_hash_senha_argon2id():
    """Testa que novas senhas são hasheadas com Argon2id."""
    password = "MinhaSenhaForte@2026"
    h = auth_2fa.hash_senha(password)
    assert h.startswith("$argon2id$")
    assert h != auth_2fa.hash_senha(password)  # Sais diferentes a cada chamada


def test_verificar_senha_argon2id(temp_crypto_dir):
    """Testa verificação bem-sucedida e rejeição com hash Argon2id."""
    password = "SenhaArgon2@Correta"
    h = auth_2fa.hash_senha(password)
    senha_file = os.path.join(temp_crypto_dir, "senha_mestre.txt")
    with open(senha_file, "w", encoding="utf-8") as f:
        f.write(h)

    with patch("assets.autenticacao_2fa.ARQUIVO_SENHA", senha_file):
        assert auth_2fa.verificar_senha(password) is True
        assert auth_2fa.verificar_senha("SenhaErrada@123") is False


def test_legacy_sha256_backward_compatibility_and_reversible_migration(temp_crypto_dir):
    """Testa compatibilidade com hash legado SHA-256 e migração segura com backup."""
    password = "SenhaLegada@SHA256"
    legacy_sha256 = hashlib.sha256(password.encode()).hexdigest()
    senha_file = os.path.join(temp_crypto_dir, "senha_mestre.txt")
    senha_bak_file = os.path.join(temp_crypto_dir, "senha_mestre.txt.bak")

    with open(senha_file, "w", encoding="utf-8") as f:
        f.write(legacy_sha256)

    with patch("assets.autenticacao_2fa.ARQUIVO_SENHA", senha_file), \
         patch("assets.autenticacao_2fa.ARQUIVO_SENHA_BAK", senha_bak_file):
        
        # Testar senha incorreta com legado
        assert auth_2fa.verificar_senha("SenhaIncorreta") is False
        assert not os.path.exists(senha_bak_file)

        # Testar senha correta com legado
        assert auth_2fa.verificar_senha(password) is True

        # Verificar que o backup com o hash original foi preservado de forma reversível
        assert os.path.exists(senha_bak_file)
        with open(senha_bak_file, "r", encoding="utf-8") as f_bak:
            assert f_bak.read().strip() == legacy_sha256

        # Verificar que o arquivo ativo foi migrado para Argon2id
        with open(senha_file, "r", encoding="utf-8") as f_new:
            new_hash = f_new.read().strip()
        assert new_hash.startswith("$argon2id$")

        # Verificar que a senha continua funcionando com o novo hash Argon2id
        assert auth_2fa.verificar_senha(password) is True
