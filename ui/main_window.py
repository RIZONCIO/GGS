"""
FortiCore Sentinel - Janela Principal
"""

import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox
from weakref import WeakKeyDictionary, WeakSet
import ttkbootstrap as ttkb
from ttkbootstrap.constants import *
import os

from ui.theme_manager import ThemeManager, center_window
from utils.config_manager import ConfigManager
from core.keepass_manager import KeePassManager
from utils.clipboard_manager import ClipboardManager
from ui.tabs.password_generator_tab import PasswordGeneratorTab
from ui.tabs.vault_tab import VaultTab
from ui.tabs.security_tab import SecurityTab
from ui.tabs.settings_tab import SettingsTab
from ui.tabs.about_tab import AboutTab
from ui.components.header import HeaderComponent
from ui.components.status_bar import StatusBarComponent
from ui.components.startup_splash import StartupSplash
from ui.tabs.phone_catalog_tab import PhoneCatalogTab
from ui.tabs.image_gallery_tab import ImageGalleryTab
from utils.notifications import play_sound


class MainWindow:
    def __init__(self):
        self.config_mgr = ConfigManager.get_instance()
        img_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "img"))
        mascot_ico = os.path.join(img_dir, "Mascote-Urso-logo.ico")
        legacy_ico = os.path.join(img_dir, "logo.ico")
        self._icon_path = mascot_ico if os.path.isfile(mascot_ico) else legacy_ico
        saved_theme = self.config_mgr.get("theme", ThemeManager.THEME_LIGHT)
        self.window = ttkb.Window(themename="litera")
        self.window.withdraw()

        # ttkbootstrap.Style creates a root when none exists, so register themes
        # only after the application's single root has been created.
        self.tm = ThemeManager.get_instance()
        self.tm.apply_theme(saved_theme)
        self.keepass_manager = KeePassManager(config_manager=self.config_mgr)
        self.startup_splash = StartupSplash(
            self.window,
            self.config_mgr,
            self.keepass_manager,
            self._finish_startup,
        )
        self._inactivity_callback = None
        self._original_fonts = WeakKeyDictionary()
        self._preference_fonts = WeakKeyDictionary()
        self._configured_toplevels = WeakSet()

        # Reforça os estilos customizados Aero
        self.tm._configure_custom_styles()

        self.clipboard_manager = ClipboardManager(
            self.window, self.config_mgr, on_error=self._clipboard_error
        )
        self.keepass_manager.on_database_opened = self._on_database_opened
        self.setup_window()
        self.create_components()
        self.window.bind_all("<KeyPress>", self._on_user_activity, add="+")
        self.window.bind_all("<ButtonPress>", self._on_user_activity, add="+")
        self.window.bind_all("<MouseWheel>", self._on_user_activity, add="+")
        self.window.bind("<Unmap>", self._on_window_unmapped, add="+")
        self.window.bind_all("<Map>", self._on_widget_mapped, add="+")
        self._configured_toplevels.add(self.window)
        self.apply_runtime_preferences()


    def setup_window(self):
        """Configura a janela principal com dimensões adequadas e centralização"""
        self.window.title(
            "FortiCore Sentinel 1.0 Beta — Cofre KeePass & Segurança Digital"
        )
        screen_width = self.window.winfo_screenwidth()
        screen_height = self.window.winfo_screenheight()
        self.window.minsize(
            min(960, max(640, screen_width - 48)),
            min(580, max(440, screen_height - 96)),
        )

        # Centralizar na tela respeitando resolução e escala
        center_window(self.window, 1150, 720)

        try:
            self.window.iconbitmap(self._icon_path)
        except tk.TclError:
            pass

        # Protocolo de fechamento
        self.window.protocol("WM_DELETE_WINDOW", self.on_closing)

    def create_components(self):
        """Cria os componentes da interface"""
        self.header = HeaderComponent(self.window)
        self.header.create()

        self.notebook_frame = ttkb.Frame(self.window)
        self.notebook_frame.pack(fill="both", expand=True, padx=12, pady=4)

        self.notebook = ttkb.Notebook(self.notebook_frame)
        self.notebook.pack(fill="both", expand=True)

        self.status_bar = StatusBarComponent(self.window)
        self.status_bar.create()

        # Ocultar barra de status se configurado
        if not self.config_mgr.get("show_status_bar", True):
            self.status_bar.status_bar.pack_forget()

        self.create_tabs()

    def create_tabs(self):
        """Cria todas as abas da aplicação"""
        # 1. Cofre KeePass (Primeira aba para foco no cofre)
        self.vault_tab = VaultTab(
            self.notebook,
            self.status_bar,
            keepass_manager=self.keepass_manager,
            clipboard_manager=self.clipboard_manager,
        )
        self.vault_tab.create()

        # 2. Gerador de Senhas
        self.password_tab = PasswordGeneratorTab(
            self.notebook,
            self.status_bar,
            keepass_manager=self.keepass_manager,
            clipboard_manager=self.clipboard_manager,
        )
        self.password_tab.create()

        # 3. Segurança
        self.security_tab = SecurityTab(
            self.notebook,
            self.status_bar,
            vault_tab_ref=self.vault_tab,
            keepass_manager=self.keepass_manager,
        )
        self.security_tab.create()

        # 4. Configurações Centralizadas
        self.settings_tab = SettingsTab(
            self.notebook, self.status_bar, main_window_ref=self
        )
        self.settings_tab.create()

        # 5. Sobre
        self.about_tab = AboutTab(self.notebook)
        self.about_tab.create()

        self.phone_catalog_tab = PhoneCatalogTab(
            self.notebook, self.status_bar, self.keepass_manager
        )
        self.phone_catalog_tab.create()

        self.image_gallery_tab = ImageGalleryTab(
            self.notebook, self.status_bar, self.keepass_manager
        )
        self.image_gallery_tab.create()

    def _finish_startup(self, failures):
        if failures:
            self.status_bar.update_status(
                "Inicialização com alertas: " + "; ".join(failures)
            )
        else:
            self.status_bar.update_status(
                "FortiCore Sentinel 1.0 Beta pronto. As verificações não são garantia absoluta."
            )
        self.window.deiconify()
        if self.config_mgr.get("start_minimized", False):
            self.window.after_idle(self.window.iconify)

    def on_closing(self):
        """Trata o fechamento da janela respeitando a preferência do usuário"""
        confirm = self.config_mgr.get("confirm_on_exit", True)
        if confirm:
            if messagebox.askyesno(
                "Sair do FortiCore Sentinel",
                "Deseja realmente fechar o FortiCore Sentinel?\n\nSeu cofre será trancado com segurança.",
                parent=self.window,
            ):
                if hasattr(self, "clipboard_manager"):
                    self.clipboard_manager.clear_owned_sensitive()
                self._cancel_inactivity_timer()
                self.keepass_manager.close_database()
                self.window.destroy()
        else:
            if hasattr(self, "clipboard_manager"):
                self.clipboard_manager.clear_owned_sensitive()
            self._cancel_inactivity_timer()
            self.keepass_manager.close_database()
            self.window.destroy()

    def apply_runtime_preferences(self):
        theme = self.config_mgr.get("theme", ThemeManager.THEME_LIGHT)
        visual_style = self.config_mgr.get("visual_style", "aero_glass")
        if self.tm.get_visual_style() != visual_style:
            self.tm.apply_visual_style(visual_style)
        if self.tm.get_current_theme() != theme:
            self.tm.apply_theme(theme)
        else:
            self.tm._configure_custom_styles()
        self.tm.apply_widget_colors(self.window)
        self._apply_interface_preferences()
        self._configure_inactivity_lock()

    def _apply_interface_preferences(self, toplevel=None):
        root = toplevel or self.window
        self.tm.apply_widget_colors(root)
        font_size = self.config_mgr.get("font_size", "normal")
        if root not in self._configured_toplevels:
            self._configured_toplevels.add(root)

        for widget in self._walk_widgets(root):
            try:
                original = self._original_fonts.setdefault(
                    widget, widget.cget("font")
                )
                font = tkfont.Font(root=widget, font=original)
                size = abs(int(font.actual("size")))
                adjusted_size = size + 2 if font_size == "large" else size
                font.configure(size=adjusted_size)
                widget.configure(font=font)
                self._preference_fonts[widget] = font
            except (tk.TclError, TypeError, ValueError):
                continue
        if root is not self.window:
            try:
                root.iconbitmap(self._icon_path)
            except tk.TclError:
                pass

    @staticmethod
    def _walk_widgets(widget):
        yield from ThemeManager._walk_widgets(widget)

    def _on_widget_mapped(self, event):
        widget = event.widget
        if isinstance(widget, str):
            if not self.window.winfo_exists():
                return
            if not self.window.tk.call("winfo", "exists", widget):
                return
            widget_path = self.window.tk.call("winfo", "toplevel", widget)
            try:
                widget = self.window.nametowidget(widget_path)
            except KeyError:
                return

        toplevel = widget.winfo_toplevel()
        if toplevel not in self._configured_toplevels:
            self.window.after_idle(
                lambda window=toplevel: self._apply_interface_preferences(window)
                if window.winfo_exists()
                else None
            )

    def _on_database_opened(self):
        self._configure_inactivity_lock()
        if hasattr(self, "phone_catalog_tab"):
            self.phone_catalog_tab.refresh()
        if hasattr(self, "image_gallery_tab"):
            self.image_gallery_tab.refresh()
        play_sound("vault_unlocked")

    def _on_user_activity(self, event=None):
        if not self.keepass_manager.is_database_locked():
            self._configure_inactivity_lock()

    def _configure_inactivity_lock(self):
        self._cancel_inactivity_timer()
        timeout = self.config_mgr.get("auto_lock_minutes", 15)
        if timeout > 0 and not self.keepass_manager.is_database_locked():
            self._inactivity_callback = self.window.after(
                timeout * 60 * 1000, self._lock_for_inactivity
            )

    def _cancel_inactivity_timer(self):
        if self._inactivity_callback is not None:
            self.window.after_cancel(self._inactivity_callback)
            self._inactivity_callback = None

    def _lock_for_inactivity(self):
        self._inactivity_callback = None
        if self.keepass_manager.is_database_locked():
            return

        if hasattr(self, "clipboard_manager"):
            self.clipboard_manager.clear_owned_sensitive()
        self._cancel_inactivity_timer()
        self.keepass_manager.close_database()
        play_sound("vault_locked")
        self.vault_tab.current_entries.clear()
        for item in self.vault_tab.vault_tree.get_children():
            self.vault_tab.vault_tree.delete(item)
        self.vault_tab.status_bar.update_entries_count("Cofre trancado")
        self.password_tab.senha_gerada.set("")
        if hasattr(self, "phone_catalog_tab"):
            self.phone_catalog_tab.clear_sensitive_view()
        if hasattr(self, "image_gallery_tab"):
            self.image_gallery_tab.clear_sensitive_view()

        for child in self.window.winfo_children():
            if isinstance(child, tk.Toplevel):
                child.destroy()

        self.status_bar.update_status(
            "Cofre trancado por inatividade. Autentique-se novamente para continuar."
        )

    def _on_window_unmapped(self, event):
        if event.widget is self.window and self.config_mgr.get(
            "lock_on_minimize", False
        ):
            self.window.after_idle(self._lock_if_minimized)

    def _lock_if_minimized(self):
        if self.window.state() == "iconic":
            self._lock_for_inactivity()

    def _clipboard_error(self, error):
        self.status_bar.update_status(f"Falha ao limpar a área de transferência: {error}")

    def run(self):
        self.window.mainloop()
