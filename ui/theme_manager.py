"""
FortiCore Sentinel - Gerenciador de Temas Windows 7 Aero
Define e aplica os temas Claro e Escuro inspirados no Windows 7 Aero.
"""

import os
import tempfile
import tkinter as tk
from tkinter import ttk
import ttkbootstrap as ttkb
from ttkbootstrap.style import ThemeDefinition
from utils.caminhos import get_pasta_cofre

# Cores do Windows 7 Aero Claro
# Inspirado nas superfícies vítreas, tons de azul aero, cinzas suaves e bordas discretas
W7_LIGHT_COLORS = {
    "primary": "#1e70b8",       # Azul Aero clássico do Windows 7
    "secondary": "#546e7a",     # Cinza azulado / ardósia suave
    "success": "#287a36",       # Verde suave Windows
    "info": "#0f7499",          # Ciano/azul informativo
    "warning": "#c86a00",       # Âmbar suave
    "danger": "#be2e2e",        # Vermelho discreto
    "light": "#edf3f8",         # Superfície clara aero de painéis
    "dark": "#17232e",          # Texto escuro / azul marinho profundo
    "bg": "#eef3f8",            # Fundo da janela (azul-cinza claro suave)
    "fg": "#16222d",            # Texto principal (alto contraste e nitidez)
    "selectbg": "#c2e0ff",      # Azul de seleção suave do Windows 7
    "selectfg": "#0a1d37",      # Texto em seleção
    "border": "#9db8d2",        # Borda de controles estilo Aero
    "inputbg": "#ffffff",       # Fundo branco puro de campos
    "inputfg": "#16222d",       # Texto dos campos
    "active": "#dbe9f6",        # Efeito hover suave
}

# Cores do Windows 7 Aero Escuro (Aero Slate / Modo Noturno Aero)
# Inspirado no tema escuro do Aero, ardósia profunda, bordas nítidas e azul aero luminoso
W7_DARK_COLORS = {
    "primary": "#3ea2f5",       # Azul Aero luminoso para superfícies escuras
    "secondary": "#72899f",     # Ardósia média
    "success": "#38a867",       # Verde equilibrado
    "info": "#2bb3d1",          # Ciano suave
    "warning": "#e0832d",       # Âmbar suave
    "danger": "#de4a4a",        # Vermelho equilibrado
    "light": "#1e2938",         # Superfície elevada de cartões
    "dark": "#0d131a",          # Fundo profundo
    "bg": "#131b24",            # Fundo principal da janela
    "fg": "#e6f0f8",            # Texto claro de alta legibilidade
    "selectbg": "#2b5580",      # Azul de seleção escuro
    "selectfg": "#ffffff",      # Texto de seleção branco
    "border": "#354759",        # Borda sutil e discreta
    "inputbg": "#19232f",       # Fundo dos campos
    "inputfg": "#f4f8fc",       # Texto dos campos
    "active": "#253445",        # Hover nos controles
}

VISUAL_STYLE_NAMES = {
    "aero_glass": "Aero Glass",
    "frutiger_aero": "Frutiger Aero",
    "windows_7_basic": "Windows 7 Basic",
    "windows_classic": "Windows Classic",
}


class ThemeManager:
    """Gerenciador centralizado de temas Windows 7 Aero"""

    _instance = None
    _initialized = False

    THEME_LIGHT = "w7_light"
    THEME_DARK = "w7_dark"

    THEME_DISPLAY_NAMES = {
        THEME_LIGHT: "Claro",
        THEME_DARK: "Escuro",
    }
    VISUAL_STYLE_NAMES = VISUAL_STYLE_NAMES

    def __new__(cls, *args, **kwargs):
        if not cls._instance:
            cls._instance = super(ThemeManager, cls).__new__(cls)
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._listeners = []
        self._style = None
        self._current_theme = self.load_saved_theme()
        from utils.config_manager import ConfigManager

        self._current_visual_style = ConfigManager.get_instance().get(
            "visual_style", "aero_glass"
        )
        self.register_custom_themes()
        self._initialized = True

    @classmethod
    def get_instance(cls):
        if not cls._instance:
            cls._instance = ThemeManager()
        return cls._instance

    def register_custom_themes(self):
        """Registers every visual-style and light/dark palette combination."""
        self._style = ttkb.Style()
        registered = set(self._style.theme_names())
        for visual_style in self.VISUAL_STYLE_NAMES:
            for theme in (self.THEME_LIGHT, self.THEME_DARK):
                name = self._theme_definition_name(visual_style, theme)
                if name in registered:
                    continue
                palette = self.palette_for(visual_style, theme)
                self._style.register_theme(
                    ThemeDefinition(
                        name=name,
                        colors=palette,
                        themetype="light" if theme == self.THEME_LIGHT else "dark",
                    )
                )

    @staticmethod
    def _theme_definition_name(visual_style, theme):
        mode = "light" if theme == ThemeManager.THEME_LIGHT else "dark"
        return f"ggs_{visual_style}_{mode}"

    @staticmethod
    def palette_for(visual_style, theme):
        if visual_style not in VISUAL_STYLE_NAMES:
            raise ValueError(f"Estilo visual desconhecido: {visual_style}")
        if theme not in (ThemeManager.THEME_LIGHT, ThemeManager.THEME_DARK):
            raise ValueError(f"Tema desconhecido: {theme}")

        palette = dict(W7_DARK_COLORS if theme == ThemeManager.THEME_DARK else W7_LIGHT_COLORS)
        if visual_style == "frutiger_aero":
            overrides = (
                {
                    "primary": "#087fa8", "success": "#278c5d", "info": "#058da5",
                    "light": "#d9f0eb", "bg": "#edf8f5", "fg": "#17363b",
                    "selectbg": "#b7e5df", "selectfg": "#12343a",
                    "border": "#86bbb5", "inputbg": "#ffffff", "inputfg": "#17363b",
                    "active": "#d2eee8",
                }
                if theme == ThemeManager.THEME_LIGHT
                else {
                    "primary": "#45c4de", "success": "#50c58a", "info": "#55d4e4",
                    "light": "#1b3941", "bg": "#10272e", "fg": "#e6f8f6",
                    "selectbg": "#28596a", "selectfg": "#ffffff",
                    "border": "#35545b", "inputbg": "#172f37", "inputfg": "#e6f8f6",
                    "active": "#24444b",
                }
            )
            palette.update(overrides)
        elif visual_style == "windows_7_basic":
            overrides = (
                {
                    "primary": "#245b9a", "success": "#377c43", "info": "#276d93",
                    "light": "#e6edf5", "bg": "#f0f3f7", "fg": "#172536",
                    "selectbg": "#bdd3ed", "selectfg": "#102846",
                    "border": "#9aaec3", "inputbg": "#ffffff", "inputfg": "#172536",
                    "active": "#d8e4f1",
                }
                if theme == ThemeManager.THEME_LIGHT
                else {
                    "primary": "#79a9e3", "success": "#73b680", "info": "#70b6d5",
                    "light": "#293646", "bg": "#1d2733", "fg": "#e5ebf2",
                    "selectbg": "#3e5b7c", "selectfg": "#ffffff",
                    "border": "#4c5c6e", "inputbg": "#222e3b", "inputfg": "#edf2f7",
                    "active": "#35465a",
                }
            )
            palette.update(overrides)
        elif visual_style == "windows_classic":
            overrides = (
                {
                    "primary": "#000080", "secondary": "#404040", "success": "#176b2c",
                    "info": "#004f7a", "warning": "#8a4c00", "danger": "#9d0000",
                    "light": "#d4d0c8", "dark": "#202020", "bg": "#d4d0c8",
                    "fg": "#000000", "selectbg": "#0a246a", "selectfg": "#ffffff",
                    "border": "#808080", "inputbg": "#ffffff", "inputfg": "#000000",
                    "active": "#c0c0c0",
                }
                if theme == ThemeManager.THEME_LIGHT
                else {
                    "primary": "#8ca9e0", "secondary": "#b0b0b0", "success": "#68b878",
                    "info": "#72b7d0", "warning": "#e1a34b", "danger": "#e17b7b",
                    "light": "#414141", "dark": "#181818", "bg": "#2d2d2d",
                    "fg": "#f0f0f0", "selectbg": "#3b5480", "selectfg": "#ffffff",
                    "border": "#707070", "inputbg": "#222222", "inputfg": "#f0f0f0",
                    "active": "#505050",
                }
            )
            palette.update(overrides)
        return palette

    def load_saved_theme(self) -> str:
        """Carrega o tema salvo em disco"""
        from utils.config_manager import ConfigManager

        theme = ConfigManager.get_instance().get("theme", self.THEME_LIGHT)
        if theme in (self.THEME_LIGHT, self.THEME_DARK):
            return theme
        return self.THEME_LIGHT

    def save_theme(self, theme_name: str):
        """Salva a escolha do tema no arquivo de configuração"""
        pasta = get_pasta_cofre()
        os.makedirs(pasta, exist_ok=True)
        config_path = os.path.join(pasta, "theme_config.txt")
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                dir=pasta,
                prefix=".theme_config-",
                suffix=".tmp",
                delete=False,
            ) as f:
                temp_path = f.name
                f.write(theme_name)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp_path, config_path)
        except OSError:
            if temp_path and os.path.exists(temp_path):
                os.remove(temp_path)
            raise

    def get_current_theme(self) -> str:
        """Retorna o nome do tema ativo"""
        return self._current_theme

    def get_visual_style(self) -> str:
        return self._current_visual_style

    def is_dark(self) -> bool:
        """Indica se o tema ativo é o escuro"""
        return self._current_theme == self.THEME_DARK

    def get_colors(self) -> dict:
        """Retorna as cores do tema ativo"""
        return self.palette_for(
            self._current_visual_style,
            self._current_theme,
        )

    def apply_theme(self, theme_name: str, window=None):
        """Changes the light/dark mode without changing the selected visual style."""
        if theme_name not in (self.THEME_LIGHT, self.THEME_DARK):
            raise ValueError(f"Tema desconhecido: {theme_name}")

        self._apply_selection(theme_name, self._current_visual_style)

    def apply_visual_style(self, visual_style: str):
        """Applies and persists a visual style while keeping light/dark mode."""
        if visual_style not in self.VISUAL_STYLE_NAMES:
            raise ValueError(f"Estilo visual desconhecido: {visual_style}")

        self._apply_selection(self._current_theme, visual_style)

    def _apply_selection(self, theme_name, visual_style):
        if not self._style:
            self._style = ttkb.Style()
        theme_id = self._theme_definition_name(visual_style, theme_name)
        if theme_id not in self._style.theme_names():
            raise RuntimeError(f"O tema visual '{theme_id}' não foi registrado.")

        from utils.config_manager import ConfigManager

        config_manager = ConfigManager.get_instance()
        previous_theme = self._current_theme
        previous_visual_style = self._current_visual_style
        previous_style = self._style.theme_use()
        config_manager.update(
            {"theme": theme_name, "visual_style": visual_style}
        )
        try:
            if previous_style != theme_id:
                self._style.theme_use(theme_id)
            self._current_theme = theme_name
            self._current_visual_style = visual_style
            self._configure_custom_styles()
            self.save_theme(theme_name)
        except Exception:
            self._current_theme = previous_theme
            self._current_visual_style = previous_visual_style
            if self._style.theme_use() != previous_style:
                self._style.theme_use(previous_style)
                self._configure_custom_styles()
            config_manager.update(
                {
                    "theme": previous_theme,
                    "visual_style": previous_visual_style,
                }
            )
            raise

        # Notificar componentes registrados
        for callback in list(self._listeners):
            try:
                callback(theme_name)
            except Exception as e:
                print(f"Erro em ouvinte de tema: {e}")

    def add_theme_listener(self, callback):
        """Registra uma função de callback para ser chamada na troca de tema"""
        if callback not in self._listeners:
            self._listeners.append(callback)

    def remove_theme_listener(self, callback):
        """Remove callback"""
        if callback in self._listeners:
            self._listeners.remove(callback)

    def _configure_custom_styles(self):
        """Refina estilos para o acabamento Windows 7 Aero"""
        if not self._style:
            return

        colors = self.get_colors()
        header_bg = colors["light"]
        header_fg = colors["fg"]

        tree_bg = colors["inputbg"]
        tree_fg = colors["fg"]
        tree_select_bg = colors["selectbg"]
        tree_select_fg = colors["selectfg"]
        heading_bg = colors["light"]
        heading_fg = colors["fg"]
        from utils.config_manager import ConfigManager

        config = ConfigManager.get_instance()
        font_size = 12 if config.get("font_size", "normal") == "large" else 10
        heading_font_size = font_size
        density = config.get("ui_density", "normal")
        row_heights = {"compact": 26, "normal": 32, "comfortable": 40}
        paddings = {
            "compact": (6, 3),
            "normal": (10, 6),
            "comfortable": (14, 9),
        }
        tab_paddings = {
            "compact": (12, 5),
            "normal": (16, 8),
            "comfortable": (20, 11),
        }
        row_height = row_heights.get(density, row_heights["normal"])
        row_height += 2 if font_size > 10 else 0
        button_padding = paddings.get(density, paddings["normal"])
        tab_padding = tab_paddings.get(density, tab_paddings["normal"])

        self._style.configure("TFrame", background=colors["bg"])
        self._style.configure("TLabel", background=colors["bg"], foreground=colors["fg"])
        self._style.configure("TLabelframe", background=colors["bg"], borderwidth=1)
        self._style.configure(
            "TLabelframe.Label",
            background=colors["bg"],
            foreground=colors["primary"],
            font=("Segoe UI", heading_font_size, "bold"),
        )
        self._style.configure(
            "TNotebook",
            background=colors["bg"],
            borderwidth=0,
            tabmargins=(4, 4, 4, 0),
        )
        self._style.configure(
            "TNotebook.Tab",
            background=colors["light"],
            foreground=colors["fg"],
            font=("Segoe UI", heading_font_size, "bold"),
            padding=tab_padding,
        )
        self._style.map(
            "TNotebook.Tab",
            background=[("selected", colors["inputbg"]), ("active", colors["active"])],
            foreground=[("selected", colors["primary"]), ("active", colors["fg"])],
        )
        self._style.configure(
            "TEntry",
            fieldbackground=colors["inputbg"],
            foreground=colors["inputfg"],
            insertcolor=colors["inputfg"],
            padding=(8, 5),
        )
        self._style.configure(
            "TCombobox",
            fieldbackground=colors["inputbg"],
            foreground=colors["inputfg"],
            arrowcolor=colors["primary"],
            padding=(6, 4),
        )
        self._style.map(
            "TCombobox",
            fieldbackground=[("readonly", colors["inputbg"]), ("disabled", colors["light"])],
            foreground=[("readonly", colors["inputfg"]), ("disabled", colors["secondary"])],
            selectbackground=[("readonly", colors["selectbg"])],
            selectforeground=[("readonly", colors["selectfg"])],
        )
        self._style.configure(
            "TCheckbutton",
            background=colors["bg"],
            foreground=colors["fg"],
            padding=(3, 2),
        )
        self._style.map(
            "TCheckbutton",
            background=[("active", colors["active"])],
            foreground=[("disabled", colors["secondary"])],
        )
        self._style.configure(
            "TRadiobutton",
            background=colors["bg"],
            foreground=colors["fg"],
            padding=(3, 2),
        )
        self._style.map(
            "TRadiobutton",
            background=[("active", colors["active"])],
            foreground=[("disabled", colors["secondary"])],
        )
        self._style.configure(
            "Horizontal.TSeparator",
            background=colors["border"],
        )
        self._style.configure(
            "Vertical.TSeparator",
            background=colors["border"],
        )
        header_relief = "raised" if self._current_visual_style == "windows_classic" else "solid"
        self._style.configure(
            "AeroHeader.TFrame",
            background=header_bg,
            relief=header_relief,
            borderwidth=2 if self._current_visual_style == "windows_classic" else 1,
        )
        self._style.configure(
            "AeroHeader.TLabel",
            background=header_bg,
            foreground=header_fg,
        )
        self._style.configure(
            "AeroStatus.TFrame",
            background=colors["light"],
            relief="solid",
            borderwidth=1,
        )
        self._style.configure(
            "AeroStatus.TLabel",
            background=colors["light"],
            foreground=colors["fg"],
        )

        self._style.configure(
            "Treeview",
            background=tree_bg,
            foreground=tree_fg,
            fieldbackground=tree_bg,
            rowheight=row_height,
            font=("Segoe UI", font_size),
            borderwidth=1,
            relief="solid",
        )
        self._style.map(
            "Treeview",
            background=[("selected", tree_select_bg)],
            foreground=[("selected", tree_select_fg)],
        )

        self._style.configure(
            "Treeview.Heading",
            background=heading_bg,
            foreground=heading_fg,
            font=("Segoe UI", heading_font_size, "bold"),
            relief="flat",
            padding=button_padding,
        )
        self._style.map(
            "Treeview.Heading",
            background=[("active", colors["active"])],
        )

        self._style.configure(
            "TButton",
            font=("Segoe UI", font_size),
            padding=button_padding,
        )
        if self._current_visual_style == "windows_classic":
            self._style.configure(
                "TButton",
                relief="raised",
                borderwidth=2,
            )
            self._style.map(
                "TButton",
                relief=[("pressed", "sunken")],
            )
            self._style.configure(
                "TEntry",
                relief="sunken",
                borderwidth=2,
            )
            self._style.configure(
                "TNotebook.Tab",
                relief="raised",
                borderwidth=1,
            )
        else:
            self._style.configure(
                "TButton",
                relief="flat",
                borderwidth=1,
            )
            self._style.configure(
                "TEntry",
                relief="flat",
                borderwidth=1,
            )
            self._style.configure(
                "TNotebook.Tab",
                relief="flat",
                borderwidth=0,
            )
        self._style.configure(
            "AeroHeaderTitle.TLabel",
            background=header_bg,
            foreground=header_fg,
            font=("Segoe UI", font_size + 6, "bold"),
        )
        self._style.configure(
            "AeroHeaderSubtitle.TLabel",
            background=header_bg,
            foreground=colors["secondary"],
            font=("Segoe UI", font_size),
        )
        self._style.configure(
            "AeroStatusTheme.TLabel",
            background=colors["light"],
            foreground=colors["secondary"],
            font=("Segoe UI", max(8, font_size - 2)),
        )

    def apply_widget_colors(self, root):
        """Applies the active palette to classic Tk widgets inside a window."""
        colors = self.get_colors()
        for widget in self._walk_widgets(root):
            try:
                if getattr(widget, "_aero_header_canvas", False):
                    continue
                if isinstance(widget, tk.Text):
                    widget.configure(
                        background=colors["inputbg"],
                        foreground=colors["inputfg"],
                        insertbackground=colors["inputfg"],
                        selectbackground=colors["selectbg"],
                        selectforeground=colors["selectfg"],
                        highlightbackground=colors["border"],
                        highlightcolor=colors["primary"],
                    )
                elif isinstance(widget, tk.Canvas):
                    widget.configure(
                        background=colors["bg"],
                        highlightbackground=colors["border"],
                        highlightcolor=colors["primary"],
                    )
                elif isinstance(widget, tk.Menu):
                    widget.configure(
                        background=colors["light"],
                        foreground=colors["fg"],
                        activebackground=colors["selectbg"],
                        activeforeground=colors["selectfg"],
                        disabledforeground=colors["secondary"],
                    )
            except tk.TclError:
                continue

    @staticmethod
    def _walk_widgets(widget):
        pending = [widget]
        while pending:
            current = pending.pop()
            yield current
            pending.extend(reversed(current.winfo_children()))


def center_window(window, width: int, height: int, parent=None):
    """
    Centraliza uma janela na tela ou em relação ao seu parent,
    respeitando a escala de exibição e limites seguros da tela.
    Garante que a janela nunca ultrapasse a área visível de trabalho.
    """
    window.update_idletasks()

    try:
        screen_w = window.winfo_screenwidth()
        screen_h = window.winfo_screenheight()
    except Exception:
        screen_w = 1920
        screen_h = 1080

    # Ajustar dimensões para não ultrapassar limites de monitores menores ou escala DPI alta
    available_width = max(320, screen_w - 40)
    available_height = max(240, screen_h - 70)
    safe_width = min(width, available_width)
    safe_height = min(height, available_height)
    try:
        min_width, min_height = map(int, window.minsize())
        min_width = min(min_width, available_width)
        min_height = min(min_height, available_height)
        window.minsize(min_width, min_height)
        safe_width = max(safe_width, min_width)
        safe_height = max(safe_height, min_height)
    except (tk.TclError, TypeError, ValueError):
        pass

    if parent and parent.winfo_viewable():
        try:
            parent_x = parent.winfo_rootx()
            parent_y = parent.winfo_rooty()
            parent_w = parent.winfo_width()
            parent_h = parent.winfo_height()

            x = parent_x + (parent_w - safe_width) // 2
            y = parent_y + (parent_h - safe_height) // 2
        except Exception:
            x = (screen_w - safe_width) // 2
            y = (screen_h - safe_height) // 2
    else:
        x = (screen_w - safe_width) // 2
        y = (screen_h - safe_height) // 2

    # Prevenir posicionamento fora da tela visível
    x = max(10, min(x, screen_w - safe_width - 10))
    y = max(10, min(y, screen_h - safe_height - 40))

    window.geometry(f"{safe_width}x{safe_height}+{x}+{y}")
