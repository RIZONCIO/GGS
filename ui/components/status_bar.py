"""
FortiCore Sentinel - Componente Status Bar com Identidade Windows 7 Aero
"""

import ttkbootstrap as ttkb
from ttkbootstrap.constants import *
from ui.theme_manager import ThemeManager


class StatusBarComponent:
    def __init__(self, parent):
        """Inicializa a barra de status"""
        self.parent = parent
        self.tm = ThemeManager.get_instance()

    def create(self):
        """Cria a barra de status"""
        self.status_bar = ttkb.Frame(
            self.parent,
            padding=(10, 4),
            style="AeroStatus.TFrame",
        )
        self.status_bar.pack(side="bottom", fill="x")

        # Status principal
        self.status_label = ttkb.Label(
            self.status_bar,
            text="Pronto - FortiCore Sentinel carregado",
            style="AeroStatus.TLabel",
        )
        self.status_label.pack(side="left", padx=5)

        # Indicador do tema ativo
        self.theme_label = ttkb.Label(
            self.status_bar,
            text=f"🎨 {self.tm.THEME_DISPLAY_NAMES.get(self.tm.get_current_theme(), 'Tema')}",
            style="AeroStatusTheme.TLabel",
        )
        self.theme_label.pack(side="right", padx=(10, 5))

        # Contador de entradas
        self.entries_count_label = ttkb.Label(
            self.status_bar,
            text="",
            style="AeroStatus.TLabel",
        )
        self.entries_count_label.pack(side="right", padx=5)

        self.update_colors()
        self.tm.add_theme_listener(self.on_theme_changed)

    def update_status(self, message):
        """Atualiza o status principal"""
        self.status_label.config(text=message)

    def update_entries_count(self, count_text):
        """Atualiza o contador de entradas"""
        self.entries_count_label.config(text=count_text)

    def update_colors(self, theme_name=None):
        """Atualiza cores e indicador de tema"""
        colors = self.tm.get_colors()
        self.status_label.configure(style="AeroStatus.TLabel")
        self.entries_count_label.configure(style="AeroStatus.TLabel")
        self.theme_label.configure(style="AeroStatusTheme.TLabel")
        self.theme_label.configure(
            text=f"🎨 {self.tm.THEME_DISPLAY_NAMES.get(self.tm.get_current_theme(), 'Aero')}",
        )

    def on_theme_changed(self, theme_name):
        """Callback executado ao mudar o tema"""
        self.update_colors(theme_name)
