"""
Testes unitários para o gerenciador de temas Windows 7 Aero (ThemeManager)
"""

import os
import pytest
from unittest.mock import patch, MagicMock
from ui.theme_manager import (
    ThemeManager,
    VISUAL_STYLE_NAMES,
    W7_LIGHT_COLORS,
    W7_DARK_COLORS,
    center_window,
)


@pytest.fixture
def temp_theme_dir(tmp_path):
    d = tmp_path / "temp_cofre"
    d.mkdir()
    return str(d)


def test_theme_colors_integrity():
    """Valida se as paletas de cores do Windows 7 Aero contêm todas as chaves obrigatórias"""
    required_keys = [
        "primary",
        "secondary",
        "success",
        "info",
        "warning",
        "danger",
        "light",
        "dark",
        "bg",
        "fg",
        "selectbg",
        "selectfg",
        "border",
        "inputbg",
        "inputfg",
        "active",
    ]

    for k in required_keys:
        assert k in W7_LIGHT_COLORS, f"Chave ausente no tema claro: {k}"
        assert k in W7_DARK_COLORS, f"Chave ausente no tema escuro: {k}"
        assert W7_LIGHT_COLORS[k].startswith("#")
        assert W7_DARK_COLORS[k].startswith("#")


def test_theme_manager_switching(temp_theme_dir):
    """Testa alternância de tema e notificação de ouvintes"""
    with patch("ui.theme_manager.get_pasta_cofre", return_value=temp_theme_dir), \
         patch("utils.config_manager.get_pasta_cofre", return_value=temp_theme_dir):

        tm = ThemeManager.get_instance()

        notified_theme = []
        def listener(t):
            notified_theme.append(t)

        tm.add_theme_listener(listener)

        tm.apply_visual_style("frutiger_aero")
        assert tm.get_visual_style() == "frutiger_aero"
        assert tm.get_current_theme() == ThemeManager.THEME_LIGHT
        assert tm._style.theme_use() == "ggs_frutiger_aero_light"

        # Aplicar tema escuro
        tm.apply_theme(ThemeManager.THEME_DARK)
        assert tm.get_current_theme() == ThemeManager.THEME_DARK
        assert tm.get_visual_style() == "frutiger_aero"
        assert tm._style.theme_use() == "ggs_frutiger_aero_dark"
        assert tm.is_dark() is True
        assert tm.get_colors() != W7_DARK_COLORS
        assert tm.get_colors()["info"] == "#55d4e4"
        assert ThemeManager.THEME_DARK in notified_theme

        tm.apply_visual_style("windows_classic")
        assert tm.get_current_theme() == ThemeManager.THEME_DARK
        assert tm._style.theme_use() == "ggs_windows_classic_dark"
        assert tm.get_colors()["bg"] == "#2d2d2d"

        # Aplicar tema claro
        tm.apply_theme(ThemeManager.THEME_LIGHT)
        assert tm.get_current_theme() == ThemeManager.THEME_LIGHT
        assert tm.is_dark() is False
        assert tm.get_visual_style() == "windows_classic"
        assert tm._style.theme_use() == "ggs_windows_classic_light"
        assert tm.get_colors()["bg"] == "#d4d0c8"
        assert ThemeManager.THEME_LIGHT in notified_theme

        assert set(VISUAL_STYLE_NAMES) == {
            "aero_glass",
            "frutiger_aero",
            "windows_7_basic",
            "windows_classic",
        }
        tm.remove_theme_listener(listener)


def test_center_window_calculation():
    """Testa se center_window calcula posições sem estourar dimensões da tela"""
    mock_win = MagicMock()
    mock_win.winfo_screenwidth.return_value = 1920
    mock_win.winfo_screenheight.return_value = 1080

    center_window(mock_win, 800, 600)

    # Verificar se geometry foi chamada com formato LxH+X+Y
    mock_win.geometry.assert_called_once()
    geom_arg = mock_win.geometry.call_args[0][0]
    assert "800x600+" in geom_arg


def test_center_window_clamps_window_and_minimum_to_small_display():
    class SmallDisplayWindow:
        def __init__(self):
            self.minimum = (960, 580)
            self.geometry_value = None

        def update_idletasks(self):
            pass

        def winfo_screenwidth(self):
            return 800

        def winfo_screenheight(self):
            return 600

        def minsize(self, *size):
            if size:
                self.minimum = size
            return self.minimum

        def geometry(self, value):
            self.geometry_value = value

    window = SmallDisplayWindow()
    center_window(window, 1150, 720)

    assert window.minimum == (760, 530)
    assert window.geometry_value.startswith("760x530+")
