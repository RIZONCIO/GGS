import os
import hashlib
import hmac
import shutil
import pytest
from unittest.mock import patch
from core.keepass_manager import KeePassManager


@pytest.fixture
def temp_vault_dir(tmp_path):
    """Cria um diretório temporário isolado para testes de cofre."""
    vault_dir = tmp_path / "temp_cofre"
    vault_dir.mkdir()
    return str(vault_dir)


def test_create_and_verify_valid_vault(temp_vault_dir):
    """Testa criação legítima e integridade de novo cofre."""
    with patch("core.keepass_manager.get_pasta_cofre", return_value=temp_vault_dir), \
         patch("tkinter.messagebox.showinfo"), \
         patch("tkinter.messagebox.showerror"), \
         patch("core.keepass_manager.KeePassManager._get_master_password", return_value="SenhaSegura@12345"):
        
        manager = KeePassManager()
        assert manager.create_database() is True
        assert os.path.exists(manager.db_path)
        assert os.path.exists(manager.hmac_key_path)
        assert os.path.exists(manager.db_path + ".hmac")

        # Verifica integridade
        assert manager._verify_database_integrity() is True


def test_tampered_vault_integrity_failure(temp_vault_dir):
    """Testa que arquivo de cofre adulterado é rejeitado e HMAC NÃO é regenerado."""
    with patch("core.keepass_manager.get_pasta_cofre", return_value=temp_vault_dir), \
         patch("tkinter.messagebox.showinfo"), \
         patch("tkinter.messagebox.showerror"), \
         patch("core.keepass_manager.KeePassManager._get_master_password", return_value="SenhaSegura@12345"):
        
        manager = KeePassManager()
        assert manager.create_database() is True
        manager.close_database()

        # Salva o HMAC legítimo original
        hmac_path = manager.db_path + ".hmac"
        with open(hmac_path, "r") as f:
            original_hmac = f.read().strip()

        # Adulterar o arquivo .kdbx
        with open(manager.db_path, "ab") as f:
            f.write(b"TAMPERED_BYTES_ADDED")

        # Verificar integridade estrita
        assert manager._verify_database_integrity() is False

        # Tentar abrir deve falhar e NÃO deve sobrescrever o HMAC original
        opened = manager.open_database()
        assert opened is False
        assert manager.db is None

        with open(hmac_path, "r") as f:
            current_hmac = f.read().strip()
        assert current_hmac == original_hmac  # HMAC não foi regenerado sobre dados adulterados!


def test_missing_hmac_file_on_existing_vault(temp_vault_dir):
    """Testa que cofre existente com HMAC ausente não é aceito automaticamente nem assinado."""
    with patch("core.keepass_manager.get_pasta_cofre", return_value=temp_vault_dir), \
         patch("tkinter.messagebox.showinfo"), \
         patch("tkinter.messagebox.showerror"), \
         patch("core.keepass_manager.KeePassManager._get_master_password", return_value="SenhaSegura@12345"):
        
        manager = KeePassManager()
        assert manager.create_database() is True
        manager.close_database()

        # Deletar arquivo HMAC
        hmac_path = manager.db_path + ".hmac"
        os.remove(hmac_path)
        assert not os.path.exists(hmac_path)

        # Deve falhar na verificação de integridade
        assert manager._verify_database_integrity() is False

        # Tentativa de abertura deve ser bloqueada e NÃO criar novo HMAC
        opened = manager.open_database()
        assert opened is False
        assert manager.db is None
        assert not os.path.exists(hmac_path)  # Não regenerou automaticamente


def test_corrupted_hmac_file_rejected(temp_vault_dir):
    """Testa que arquivo HMAC corrompido, vazio ou ilegível é rejeitado."""
    with patch("core.keepass_manager.get_pasta_cofre", return_value=temp_vault_dir), \
         patch("tkinter.messagebox.showinfo"), \
         patch("tkinter.messagebox.showerror"), \
         patch("core.keepass_manager.KeePassManager._get_master_password", return_value="SenhaSegura@12345"):
        
        manager = KeePassManager()
        assert manager.create_database() is True
        manager.close_database()

        hmac_path = manager.db_path + ".hmac"
        tmp_hmac = hmac_path + ".test"
        
        # Teste com HMAC vazio
        with open(tmp_hmac, "w") as f:
            f.write("")
        os.replace(tmp_hmac, hmac_path)
        assert manager._verify_database_integrity() is False
        assert manager.open_database() is False

        # Teste com HMAC de tamanho incorreto/inválido
        with open(tmp_hmac, "w") as f:
            f.write("corrupted_short_hmac")
        os.replace(tmp_hmac, hmac_path)
        assert manager._verify_database_integrity() is False
        assert manager.open_database() is False


def test_missing_hmac_key_on_existing_vault(temp_vault_dir):
    """Testa que cofre existente sem chave HMAC não gera nova chave silenciosamente."""
    with patch("core.keepass_manager.get_pasta_cofre", return_value=temp_vault_dir), \
         patch("tkinter.messagebox.showinfo"), \
         patch("tkinter.messagebox.showerror"), \
         patch("core.keepass_manager.KeePassManager._get_master_password", return_value="SenhaSegura@12345"):
        
        manager = KeePassManager()
        assert manager.create_database() is True
        manager.close_database()

        # Remover .hmac_key
        os.remove(manager.hmac_key_path)

        # Nova instância do manager
        manager2 = KeePassManager()
        assert manager2._verify_database_integrity() is False
        with pytest.raises(FileNotFoundError):
            manager2._ensure_hmac_key(creating_new=False)
        assert not os.path.exists(manager2.hmac_key_path)


def test_restore_database_procedure(temp_vault_dir, tmp_path):
    """Testa procedimento legítimo de recuperação/restauração de backup."""
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    backup_file = str(backup_dir / "vault_backup.kdbx")

    with patch("core.keepass_manager.get_pasta_cofre", return_value=temp_vault_dir), \
         patch("tkinter.messagebox.showinfo"), \
         patch("tkinter.messagebox.showerror"), \
         patch("core.keepass_manager.KeePassManager._get_master_password", return_value="SenhaSegura@12345"):
        
        manager = KeePassManager()
        assert manager.create_database() is True
        
        # Criar backup válido
        assert manager.backup_database(backup_file) is True
        assert os.path.exists(backup_file)
        assert os.path.exists(backup_file + ".hmac")

        # Corromper cofre principal
        with open(manager.db_path, "wb") as f:
            f.write(b"CORRUPTED_PRIMARY_VAULT")
        assert manager._verify_database_integrity() is False

        # Restaurar backup legítimo
        assert manager.restore_database(backup_file) is True
        assert manager._verify_database_integrity() is True

        tampered_backup = str(backup_dir / "tampered_backup.kdbx")
        for suffix in ("", ".hmac", ".hmac_key"):
            shutil.copy2(backup_file + suffix, tampered_backup + suffix)
        with open(tampered_backup, "ab") as f:
            f.write(b"TAMPERED_BACKUP")
        with open(manager.db_path, "rb") as f:
            current_database = f.read()

        assert manager.restore_database(tampered_backup) is False
        with open(manager.db_path, "rb") as f:
            assert f.read() == current_database


def test_automatic_backup_contains_database_and_integrity_sidecars(temp_vault_dir):
    class BackupConfig:
        @staticmethod
        def get(key, default=None):
            return True if key == "auto_backup" else default

    with patch("core.keepass_manager.get_pasta_cofre", return_value=temp_vault_dir), \
         patch("tkinter.messagebox.showinfo"), \
         patch("tkinter.messagebox.showerror"), \
         patch("core.keepass_manager.KeePassManager._get_master_password", return_value="SenhaSegura@12345"):
        manager = KeePassManager(config_manager=BackupConfig())
        assert manager.create_database() is True

        backup_dir = os.path.join(temp_vault_dir, "backups")
        backups = [name for name in os.listdir(backup_dir) if name.endswith(".kdbx")]
        assert len(backups) == 1
        backup_path = os.path.join(backup_dir, backups[0])
        assert os.path.exists(backup_path + ".hmac")
        assert os.path.exists(backup_path + ".hmac_key")

        with open(backup_path, "rb") as f:
            data = f.read()
        with open(backup_path + ".hmac_key", "rb") as f:
            key = f.read()
        with open(backup_path + ".hmac", "r", encoding="utf-8") as f:
            expected_hmac = f.read().strip()
        assert hmac.compare_digest(
            hmac.new(key, data, hashlib.sha256).hexdigest(), expected_hmac
        )


def test_backup_copy_never_overwrites_existing_files(temp_vault_dir, tmp_path):
    backup_path = tmp_path / "existing.kdbx"
    backup_path.write_bytes(b"keep existing contents")
    (tmp_path / "existing.kdbx.hmac").write_bytes(b"existing signature")

    with patch("core.keepass_manager.get_pasta_cofre", return_value=temp_vault_dir), \
         patch("tkinter.messagebox.showinfo"), \
         patch("tkinter.messagebox.showerror"), \
         patch("core.keepass_manager.KeePassManager._get_master_password", return_value="SenhaSegura@12345"):
        manager = KeePassManager()
        assert manager.create_database() is True
        assert manager.backup_database(str(backup_path)) is False

    assert backup_path.read_bytes() == b"keep existing contents"
    assert (tmp_path / "existing.kdbx.hmac").read_bytes() == b"existing signature"
