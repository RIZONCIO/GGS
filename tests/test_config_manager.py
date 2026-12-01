"""
Testes unitários para o gerenciador central de configurações (ConfigManager)
"""

import os
import json
import pytest
from unittest.mock import patch
from utils.config_manager import ConfigManager, DEFAULT_CONFIG


@pytest.fixture
def temp_config_dir(tmp_path):
    config_dir = tmp_path / "temp_cofre"
    config_dir.mkdir()
    return str(config_dir)


def test_config_manager_defaults(temp_config_dir):
    """Testa carregamento de valores padrão"""
    with patch("utils.config_manager.get_pasta_cofre", return_value=temp_config_dir):
        # Resetar singleton para teste
        ConfigManager._instance = None
        cm = ConfigManager.get_instance()

        assert cm.get("theme") in ("w7_light", "w7_dark")
        assert cm.get("show_status_bar") is True
        assert cm.get("confirm_on_exit") is True
        assert cm.get("auto_backup") is True
        assert cm.get("sound_effects_enabled") is True
        assert cm.get("auto_clear_clipboard_seconds") == 30
        assert cm.get("auto_lock_minutes") == 15


def test_config_manager_save_and_reload(temp_config_dir):
    """Testa alteração e persistência em arquivo JSON"""
    with patch("utils.config_manager.get_pasta_cofre", return_value=temp_config_dir):
        ConfigManager._instance = None
        cm = ConfigManager.get_instance()

        # Alterar configurações das 4 seções
        cm.set("theme", "w7_dark")
        cm.set("visual_style", "frutiger_aero")
        cm.set("font_size", "large")
        cm.set("show_status_bar", False)
        cm.set("auto_clear_clipboard_seconds", 60)
        cm.set("auto_lock_minutes", 30)
        cm.set("sound_effects_enabled", False)

        # Verificar se arquivo JSON foi escrito
        json_path = os.path.join(temp_config_dir, "app_config.json")
        assert os.path.exists(json_path)

        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        assert data["theme"] == "w7_dark"
        assert data["visual_style"] == "frutiger_aero"
        assert data["font_size"] == "large"
        assert data["show_status_bar"] is False
        assert data["auto_clear_clipboard_seconds"] == 60
        assert data["auto_lock_minutes"] == 30
        assert data["sound_effects_enabled"] is False

        # Reinicializar instância para testar recarga
        ConfigManager._instance = None
        cm_reloaded = ConfigManager.get_instance()
        assert cm_reloaded.get("theme") == "w7_dark"
        assert cm_reloaded.get("visual_style") == "frutiger_aero"
        assert cm_reloaded.get("font_size") == "large"
        assert cm_reloaded.get("show_status_bar") is False
        assert cm_reloaded.get("sound_effects_enabled") is False


def test_config_manager_reset_to_defaults(temp_config_dir):
    """Testa restauração de configurações padrão de fábrica"""
    with patch("utils.config_manager.get_pasta_cofre", return_value=temp_config_dir):
        ConfigManager._instance = None
        cm = ConfigManager.get_instance()

        cm.set("theme", "w7_dark")
        cm.set("auto_lock_minutes", 5)

        cm.reset_to_defaults()
        assert cm.get("theme") == DEFAULT_CONFIG["theme"]
        assert cm.get("auto_lock_minutes") == DEFAULT_CONFIG["auto_lock_minutes"]


def test_config_manager_recovers_invalid_persisted_preference(temp_config_dir):
    with patch("utils.config_manager.get_pasta_cofre", return_value=temp_config_dir):
        with open(os.path.join(temp_config_dir, "app_config.json"), "w", encoding="utf-8") as f:
            json.dump(
                {
                    "theme": "unknown",
                    "auto_lock_minutes": "15",
                    "notify_actions": "false",
                },
                f,
            )

        ConfigManager._instance = None
        cm = ConfigManager.get_instance()
        assert cm.get("theme") == DEFAULT_CONFIG["theme"]
        assert cm.get("auto_lock_minutes") == DEFAULT_CONFIG["auto_lock_minutes"]
        assert cm.get("notify_actions") is DEFAULT_CONFIG["notify_actions"]


def test_config_manager_rejects_invalid_runtime_values(temp_config_dir):
    with patch("utils.config_manager.get_pasta_cofre", return_value=temp_config_dir):
        ConfigManager._instance = None
        cm = ConfigManager.get_instance()
        with pytest.raises(ValueError, match="auto_lock_minutes"):
            cm.update({"auto_lock_minutes": "15"})
        assert cm.get("auto_lock_minutes") == DEFAULT_CONFIG["auto_lock_minutes"]
        with pytest.raises(ValueError, match="visual_style"):
            cm.set("visual_style", "unknown")


def test_json_theme_preference_takes_precedence_over_legacy_file(temp_config_dir):
    with patch("utils.config_manager.get_pasta_cofre", return_value=temp_config_dir):
        with open(
            os.path.join(temp_config_dir, "app_config.json"),
            "w",
            encoding="utf-8",
        ) as config_file:
            json.dump({"theme": "w7_dark"}, config_file)
        with open(
            os.path.join(temp_config_dir, "theme_config.txt"),
            "w",
            encoding="utf-8",
        ) as legacy_file:
            legacy_file.write("w7_light")

        ConfigManager._instance = None
        manager = ConfigManager.get_instance()

        assert manager.get("theme") == "w7_dark"


def test_invalid_saved_visual_style_falls_back_to_default(temp_config_dir):
    with patch("utils.config_manager.get_pasta_cofre", return_value=temp_config_dir):
        with open(
            os.path.join(temp_config_dir, "app_config.json"),
            "w",
            encoding="utf-8",
        ) as config_file:
            json.dump({"visual_style": "made_up"}, config_file)

        ConfigManager._instance = None
        manager = ConfigManager.get_instance()

        assert manager.get("visual_style") == DEFAULT_CONFIG["visual_style"]
