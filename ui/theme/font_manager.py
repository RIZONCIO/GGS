"""Load bundled interface fonts and expose system fallback families."""

from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase


FONT_DIRECTORY = Path(__file__).resolve().parents[1] / "assets" / "fonts"


class FontManager:
    UI_FALLBACKS = ("Geist", "Segoe UI", "Arial")
    MONO_FALLBACKS = ("JetBrains Mono", "Cascadia Code", "Consolas")

    _loaded = False
    _font_ids = []
    _ui_family = "Geist"
    _mono_family = "JetBrains Mono"

    @classmethod
    def load(cls):
        if cls._loaded:
            return
        cls._ui_family = cls._load_font(
            FONT_DIRECTORY / "Geist-Variable.ttf", cls.UI_FALLBACKS
        )
        cls._mono_family = cls._load_font(
            FONT_DIRECTORY / "JetBrainsMono-Variable.ttf", cls.MONO_FALLBACKS
        )
        cls._loaded = True

    @classmethod
    def _load_font(cls, path: Path, fallbacks: tuple[str, ...]) -> str:
        if not path.is_file():
            return fallbacks[1]
        font_id = QFontDatabase.addApplicationFont(str(path))
        if font_id < 0:
            raise RuntimeError(f"Não foi possível carregar a fonte: {path.name}")
        families = QFontDatabase.applicationFontFamilies(font_id)
        if not families:
            raise RuntimeError(f"A fonte não declara uma família: {path.name}")
        cls._font_ids.append(font_id)
        return families[0]

    @classmethod
    def ui_family(cls) -> str:
        return cls._ui_family

    @classmethod
    def mono_family(cls) -> str:
        return cls._mono_family

    @classmethod
    def application_font(cls, size: int, monospace: bool = False) -> QFont:
        fallbacks = cls.MONO_FALLBACKS if monospace else cls.UI_FALLBACKS
        font = QFont()
        font.setFamilies(list(fallbacks))
        font.setPointSize(size)
        return font
