"""
FortiCore Sentinel - Gerenciador Central de Configurações
Gerencia e persiste preferências de Aparência, Interface, Geral e Segurança.
"""

import json
import os
import tempfile
from typing import Any, Dict
from utils.caminhos import get_pasta_cofre

DEFAULT_CONFIG: Dict[str, Any] = {
    "language": "pt-BR",
    # 1. Aparência
    "theme": "w7_light",                # "w7_light" ou "w7_dark"
    "visual_style": "aero_glass",       # "aero_glass", "frutiger_aero", "windows_7_basic", "windows_classic"
    "qt_visual_style": "aero_glass",    # Identidade visual exclusiva do piloto Qt
    "font_size": "normal",              # "normal" ou "large"
    "ui_density": "normal",             # "compact", "normal", "comfortable"
    "qt_window_width": 1120,
    "qt_window_height": 740,
    
    # 2. Interface
    "show_status_bar": True,            # Exibir barra de status
    "confirm_on_exit": True,            # Confirmar ao sair
    "mask_passwords_by_default": True,  # Ocultar campos sensíveis por padrão
    "interactive_tutorials_enabled": True, # Exibir tutoriais interativos ao abrir as páginas
    "tutorials_completed": {},          # Progresso persistente dos tutoriais concluídos
    "tutorials_dismissed": {},          # Tutoriais dispensados ou pulados pelo usuário
    
    # 3. Geral
    "auto_backup": True,                # Backup automático ao salvar
    "auto_clear_clipboard_seconds": 30, # 0 (desativado), 15, 30, 60
    "notify_actions": True,             # Notificações visuais
    "start_minimized": False,           # Iniciar minimizado
    "sound_effects_enabled": True,      # Efeitos sonoros do aplicativo
    "sound_volume": 50,                 # Volume individual dos efeitos Qt (0-100)
    
    # 4. Segurança e Privacidade
    "auto_lock_minutes": 15,            # 0 (desativado), 5, 15, 30
    "lock_on_minimize": False,          # Trancar cofre ao minimizar
    "clear_search_on_close": True,      # Limpar busca ao fechar ou alternar
    "environment_inspector_prompted": False,
}


class ConfigManager:
    """Singleton para persistência e leitura das configurações do software"""

    _instance = None
    _config: Dict[str, Any] = {}

    def __new__(cls):
        if not cls._instance:
            cls._instance = super(ConfigManager, cls).__new__(cls)
            cls._instance._load_config()
        return cls._instance

    @classmethod
    def get_instance(cls):
        if not cls._instance:
            cls._instance = ConfigManager()
        return cls._instance

    def _get_config_path(self) -> str:
        pasta = get_pasta_cofre()
        if not os.path.exists(pasta):
            os.makedirs(pasta)
        return os.path.join(pasta, "app_config.json")

    def _load_config(self):
        """Carrega configurações do arquivo JSON ou inicializa com valores padrão"""
        self._config = dict(DEFAULT_CONFIG)
        config_path = self._get_config_path()
        has_saved_theme = False

        if os.path.exists(config_path):
            try:
                with open(config_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    if isinstance(loaded, dict):
                        self._config.update(loaded)
                        has_saved_theme = loaded.get("theme") in (
                            "w7_light",
                            "w7_dark",
                        )
            except Exception as e:
                print(f"Erro ao carregar app_config.json: {e}")

        # Sincronizar com theme_config.txt legado se existir
        legacy_theme_path = os.path.join(get_pasta_cofre(), "theme_config.txt")
        if not has_saved_theme and os.path.exists(legacy_theme_path):
            try:
                with open(legacy_theme_path, "r", encoding="utf-8") as f:
                    t = f.read().strip()
                    if t in ("w7_light", "w7_dark"):
                        self._config["theme"] = t
            except Exception:
                pass

        self._normalize_loaded_config()

    @staticmethod
    def _is_valid_value(key: str, value: Any) -> bool:
        if key == "language":
            return value in ("pt-BR", "pt-PT", "en", "es", "ru")
        if key == "theme":
            return value in ("w7_light", "w7_dark")
        if key == "visual_style":
            return value in {
                "aero_glass",
                "frutiger_aero",
                "windows_7_basic",
                "windows_classic",
            }
        if key == "qt_visual_style":
            return value in {
                "aero_glass",
                "windows_7_basic",
                "frutiger_aero",
                "luna_blue",
                "luna_silver",
                "luna_olive",
                "windows_classic",
            }
        if key == "font_size":
            return value in ("normal", "large")
        if key == "ui_density":
            return value in ("compact", "normal", "comfortable")
        if key in {
            "show_status_bar",
            "confirm_on_exit",
            "mask_passwords_by_default",
            "auto_backup",
            "notify_actions",
            "start_minimized",
            "sound_effects_enabled",
            "lock_on_minimize",
            "clear_search_on_close",
            "interactive_tutorials_enabled",
        }:
            return type(value) is bool
        if key == "auto_clear_clipboard_seconds":
            return type(value) is int and value in (0, 15, 30, 60)
        if key == "auto_lock_minutes":
            return type(value) is int and value in (0, 5, 15, 30)
        if key == "qt_window_width":
            return type(value) is int and 760 <= value <= 2400
        if key == "qt_window_height":
            return type(value) is int and 520 <= value <= 1600
        if key == "sound_volume":
            return type(value) is int and 0 <= value <= 100
        return True

    def _normalize_loaded_config(self):
        for key, default in DEFAULT_CONFIG.items():
            if not self._is_valid_value(key, self._config.get(key)):
                self._config[key] = default

    def save_config(self):
        """Salva as configurações atuais no arquivo JSON"""
        self._write_config(self._config)

    def _write_config(self, config):
        config_path = self._get_config_path()
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                dir=os.path.dirname(config_path),
                prefix=".app_config-",
                suffix=".tmp",
                delete=False,
            ) as f:
                temp_path = f.name
                json.dump(config, f, indent=4, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp_path, config_path)
        except OSError as error:
            if temp_path and os.path.exists(temp_path):
                os.remove(temp_path)
            raise OSError(f"Erro ao salvar app_config.json: {error}") from error

    def update(self, values: Dict[str, Any]):
        """Persists a group of settings before making them active in memory."""
        for key, value in values.items():
            if not self._is_valid_value(key, value):
                raise ValueError(f"Valor inválido para a configuração '{key}'.")
        updated_config = dict(self._config)
        updated_config.update(values)
        self._write_config(updated_config)
        self._config = updated_config

    def get(self, key: str, default: Any = None) -> Any:
        """Obtém uma configuração pelo nome"""
        return self._config.get(key, default if default is not None else DEFAULT_CONFIG.get(key))

    def set(self, key: str, value: Any, auto_save: bool = True):
        """Define e opcionalmente persiste uma configuração"""
        if auto_save:
            self.update({key: value})
        else:
            if not self._is_valid_value(key, value):
                raise ValueError(f"Valor inválido para a configuração '{key}'.")
            self._config[key] = value

    def reset_to_defaults(self):
        """Restaura todas as configurações para os valores de fábrica"""
        defaults = dict(DEFAULT_CONFIG)
        self._write_config(defaults)
        self._config = defaults
