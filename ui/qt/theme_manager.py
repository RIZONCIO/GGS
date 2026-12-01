"""FortiCore Sentinel's shared Qt design system."""

from pathlib import Path

from PySide6.QtWidgets import QApplication

from ui.theme.font_manager import FontManager
from ui.theme.tokens import COLORS, DENSITY_SPACING, FONT_SIZES
from utils.config_manager import ConfigManager


VISUAL_STYLES = {"forticore_sentinel": "FortiCore Sentinel"}
_STYLESHEET_PATH = Path(__file__).resolve().parents[1] / "theme" / "styles.qss"


def stylesheet_for(
    style_name: str = "forticore_sentinel",
    font_size: str = "normal",
    density: str = "normal",
) -> str:
    """Render the single supported visual identity from shared tokens."""
    if style_name not in VISUAL_STYLES:
        raise ValueError(f"Estilo visual Qt desconhecido: {style_name}")
    if font_size not in FONT_SIZES:
        raise ValueError(f"Tamanho de fonte Qt desconhecido: {font_size}")
    if density not in DENSITY_SPACING:
        raise ValueError(f"Densidade Qt desconhecida: {density}")

    replacements = {
        **{name.upper(): value for name, value in COLORS.items()},
        "UI_FONT": FontManager.ui_family(),
        "MONO_FONT": FontManager.mono_family(),
        "FONT_SIZE": str(FONT_SIZES[font_size]),
        "VERTICAL_PADDING": str(DENSITY_SPACING[density]),
    }
    stylesheet = _STYLESHEET_PATH.read_text(encoding="utf-8")
    for token, value in replacements.items():
        stylesheet = stylesheet.replace(f"@{token}@", value)
    return stylesheet


class QtThemeManager:
    """Apply the centrally defined FortiCore palette and font preferences."""

    CONFIG_KEY = "qt_visual_style"
    STYLE_NAME = "forticore_sentinel"

    def __init__(self, config_manager=None):
        self.config_manager = config_manager or ConfigManager.get_instance()

    def current_style(self) -> str:
        return self.STYLE_NAME

    def apply(
        self,
        application: QApplication,
        style_name: str = STYLE_NAME,
        persist: bool = True,
    ) -> None:
        if style_name not in VISUAL_STYLES:
            raise ValueError(f"Estilo visual Qt desconhecido: {style_name}")
        font_size = self.config_manager.get("font_size", "normal")
        density = self.config_manager.get("ui_density", "normal")
        if font_size not in FONT_SIZES:
            raise ValueError(f"Tamanho de fonte Qt desconhecido: {font_size}")
        if density not in DENSITY_SPACING:
            raise ValueError(f"Densidade Qt desconhecida: {density}")

        FontManager.load()
        if persist:
            self.config_manager.set(self.CONFIG_KEY, self.STYLE_NAME)
        application.setStyle("Fusion")
        application.setFont(FontManager.application_font(FONT_SIZES[font_size]))
        application.setStyleSheet(
            stylesheet_for(self.STYLE_NAME, font_size=font_size, density=density)
        )
