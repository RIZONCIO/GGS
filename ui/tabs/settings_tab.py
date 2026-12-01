"""
FortiCore Sentinel - Aba de Configurações Centralizadas
Concentra todas as preferências de Aparência, Interface, Geral e Segurança do software.
"""

import os
import logging
import shutil
import tkinter as tk
import ttkbootstrap as ttkb
from ttkbootstrap.constants import *

from ui.theme_manager import ThemeManager
from utils.config_manager import ConfigManager
from utils.notifications import messagebox, show_info, update_status
from utils.caminhos import get_pasta_cofre
from ui.components.scrollable_frame import ScrollableFrame
from utils.sound_manager import SoundManager

_LOGGER = logging.getLogger(__name__)


class SettingsTab:
    def __init__(self, notebook, status_bar, main_window_ref=None):
        """Inicializa a aba de configurações do software"""
        self.notebook = notebook
        self.status_bar = status_bar
        self.main_window_ref = main_window_ref
        self.tm = ThemeManager.get_instance()
        self.config_mgr = ConfigManager.get_instance()

        # Variáveis reativas de configuração
        self._init_variables()

    def _init_variables(self):
        """Inicializa variáveis Tkinter a partir do ConfigManager"""
        cfg = self.config_mgr

        def set_variable(name, variable_type, value):
            variable = getattr(self, name, None)
            if variable is None:
                setattr(self, name, variable_type(value=value))
            else:
                variable.set(value)

        # 1. Aparência
        set_variable("theme_var", tk.StringVar, self.tm.get_current_theme())
        set_variable(
            "visual_style_var",
            tk.StringVar,
            cfg.get("visual_style", "aero_glass"),
        )
        set_variable("font_size_var", tk.StringVar, cfg.get("font_size", "normal"))
        set_variable("density_var", tk.StringVar, cfg.get("ui_density", "normal"))

        # 2. Interface
        set_variable(
            "show_status_bar_var", tk.BooleanVar, cfg.get("show_status_bar", True)
        )
        set_variable(
            "confirm_on_exit_var", tk.BooleanVar, cfg.get("confirm_on_exit", True)
        )
        set_variable(
            "mask_passwords_var",
            tk.BooleanVar,
            cfg.get("mask_passwords_by_default", True),
        )

        # 3. Geral
        set_variable("auto_backup_var", tk.BooleanVar, cfg.get("auto_backup", True))
        set_variable(
            "clipboard_timeout_var",
            tk.IntVar,
            cfg.get("auto_clear_clipboard_seconds", 30),
        )
        set_variable(
            "notify_actions_var", tk.BooleanVar, cfg.get("notify_actions", True)
        )
        set_variable(
            "sound_effects_enabled_var",
            tk.BooleanVar,
            cfg.get("sound_effects_enabled", True),
        )
        set_variable(
            "start_minimized_var", tk.BooleanVar, cfg.get("start_minimized", False)
        )

        # 4. Segurança e Privacidade
        set_variable("auto_lock_var", tk.IntVar, cfg.get("auto_lock_minutes", 15))
        set_variable(
            "lock_on_minimize_var",
            tk.BooleanVar,
            cfg.get("lock_on_minimize", False),
        )
        set_variable(
            "clear_search_var",
            tk.BooleanVar,
            cfg.get("clear_search_on_close", True),
        )

    def create(self):
        """Cria a aba de configurações centralizada"""
        self.tab_frame = ttkb.Frame(self.notebook)
        self.notebook.add(self.tab_frame, text="⚙️ Configurações")

        # Container com rolagem responsiva
        self.scrollable = ScrollableFrame(self.tab_frame)
        self.scrollable.pack(fill="both", expand=True, padx=10, pady=10)
        container = self.scrollable.content

        # Seções de configurações
        self.create_visual_style_section(container)
        self.create_appearance_section(container)
        self.create_aero_features_section(container)
        self.create_sound_effects_section(container)
        self.create_interface_section(container)
        self.create_general_section(container)
        self.create_security_privacy_section(container)
        self.create_actions_bar(container)

    def create_visual_style_section(self, parent):
        frame = ttkb.LabelFrame(
            parent,
            text="Estilo Visual",
            bootstyle="primary",
            padding=15,
        )
        frame.pack(fill="x", expand=True, pady=(0, 15))

        ttkb.Label(
            frame,
            text="Escolha uma identidade visual. O tema claro/escuro continua independente.",
            wraplength=800,
            justify="left",
        ).pack(anchor="w", pady=(0, 10))

        choices = ttkb.Frame(frame)
        choices.pack(fill="x")
        for column in range(2):
            choices.columnconfigure(column, weight=1)

        self.style_preview_canvases = {}
        for index, (style_name, display_name) in enumerate(
            self.tm.VISUAL_STYLE_NAMES.items()
        ):
            card = ttkb.LabelFrame(
                choices,
                text=display_name,
                padding=8,
            )
            card.grid(
                row=index // 2,
                column=index % 2,
                sticky="nsew",
                padx=(0, 8) if index % 2 == 0 else (8, 0),
                pady=5,
            )
            preview = tk.Canvas(
                card,
                height=58,
                highlightthickness=1,
                highlightbackground=self.tm.get_colors()["border"],
            )
            preview.pack(fill="x", expand=True, pady=(0, 5))
            self.style_preview_canvases[style_name] = preview
            preview.bind(
                "<Configure>",
                lambda _event, name=style_name: self._draw_style_preview(name),
            )
            ttkb.Radiobutton(
                card,
                text=f"Usar {display_name}",
                value=style_name,
                variable=self.visual_style_var,
                command=self.on_visual_style_changed,
                bootstyle="primary",
            ).pack(anchor="w")
            self._draw_style_preview(style_name)

    def _draw_style_preview(self, visual_style):
        preview = self.style_preview_canvases.get(visual_style)
        if preview is None:
            return
        width = max(preview.winfo_width(), 160)
        height = max(preview.winfo_height(), 58)
        colors = self.tm.palette_for(visual_style, self.tm.get_current_theme())
        preview.delete("all")
        preview.create_rectangle(
            0,
            0,
            width,
            height,
            fill=colors["bg"],
            outline=colors["border"],
        )
        preview.create_rectangle(
            5,
            5,
            width - 5,
            height - 19,
            fill=colors["light"],
            outline=colors["border"],
        )
        preview.create_rectangle(
            5,
            5,
            width - 5,
            19,
            fill=colors["primary"],
            outline=colors["primary"],
        )
        preview.create_text(
            12,
            12,
            text="FortiCore Sentinel",
            fill=self._preview_text_color(colors["primary"]),
            anchor="w",
            font=("Segoe UI", 8, "bold"),
        )
        preview.create_rectangle(
            12,
            height - 29,
            width * 0.62,
            height - 23,
            fill=colors["inputbg"],
            outline=colors["border"],
        )
        preview.create_rectangle(
            width * 0.69,
            height - 32,
            width - 12,
            height - 21,
            fill=colors["selectbg"],
            outline=colors["primary"],
        )

    @staticmethod
    def _preview_text_color(background):
        channels = [int(background[index : index + 2], 16) / 255 for index in (1, 3, 5)]
        luminance = sum(
            weight
            * (
                channel / 12.92
                if channel <= 0.04045
                else ((channel + 0.055) / 1.055) ** 2.4
            )
            for weight, channel in zip((0.2126, 0.7152, 0.0722), channels)
        )
        return "#000000" if luminance > 0.179 else "#ffffff"

    def create_aero_features_section(self, parent):
        frame = ttkb.LabelFrame(
            parent,
            text="Recursos inspirados no Aero",
            bootstyle="info",
            padding=15,
        )
        frame.pack(fill="x", expand=True, pady=(0, 15))

        features = (
            (
                "Aero Peek",
                "As miniaturas da barra de tarefas são controladas pelo Windows. "
                "Elas podem refletir o conteúdo visível da janela; o FortiCore não "
                "expõe prévias de campos secretos separadamente.",
            ),
            (
                "Aero Snap",
                "O encaixe e o redimensionamento de janelas permanecem sob controle "
                "dos recursos nativos do Windows.",
            ),
            (
                "Aero Shake",
                "A minimização de outras janelas segue o comportamento nativo do "
                "Windows, sem gestos simulados pelo aplicativo.",
            ),
        )
        for title, description in features:
            row = ttkb.Frame(frame)
            row.pack(fill="x", pady=3)
            ttkb.Label(
                row,
                text=title,
                font=("Segoe UI", 10, "bold"),
                width=14,
            ).pack(side="left", anchor="n")
            description_label = ttkb.Label(
                row,
                text=description,
                wraplength=480,
                justify="left",
            )
            description_label.pack(side="left", fill="x", expand=True)
            row.bind(
                "<Configure>",
                lambda event, label=description_label: label.configure(
                    wraplength=max(240, event.width - 130)
                ),
                add="+",
            )

    def create_sound_effects_section(self, parent):
        frame = ttkb.LabelFrame(
            parent,
            text="Efeitos Sonoros",
            bootstyle="primary",
            padding=15,
        )
        frame.pack(fill="x", expand=True, pady=(0, 15))

        ttkb.Checkbutton(
            frame,
            text="Ativar efeitos sonoros para notificações e ações importantes",
            variable=self.sound_effects_enabled_var,
            command=self.on_sound_effects_toggled,
            bootstyle="primary",
        ).pack(anchor="w", pady=(0, 8))

        try:
            manager = SoundManager.get_instance()
            available = manager.availability()
            self.sound_manager_error = None
        except Exception as error:
            _LOGGER.exception("Unable to inspect application sound files")
            manager = None
            available = {event: None for event in SoundManager.SOUND_FILES}
            self.sound_manager_error = str(error)
        self.sound_manager = manager
        preview_row = ttkb.Frame(frame)
        preview_row.pack(fill="x", pady=4)
        ttkb.Label(
            preview_row,
            text="Prévia:",
            font=("Segoe UI", 10, "bold"),
        ).pack(side="left", padx=(0, 8))
        self.sound_preview_var = tk.StringVar(
            value=SoundManager.EVENT_LABELS["notification"]
        )
        self._sound_event_by_label = {
            label: event for event, label in SoundManager.EVENT_LABELS.items()
        }
        ttkb.Combobox(
            preview_row,
            textvariable=self.sound_preview_var,
            values=list(self._sound_event_by_label),
            state="readonly",
            width=30,
        ).pack(side="left", padx=(0, 8))
        ttkb.Button(
            preview_row,
            text="▶ Reproduzir",
            command=self.preview_sound,
            bootstyle="info",
        ).pack(side="left")

        ttkb.Label(
            frame,
            text=(
                f"Arquivos disponíveis: {sum(path is not None for path in available.values())}"
                f"/{len(available)}. WAV ausentes podem ser fornecidos em "
                "assets/sounds/windows7/."
            ),
            wraplength=760,
            justify="left",
        ).pack(anchor="w", pady=(6, 2))
        missing_labels = [
            SoundManager.EVENT_LABELS[event]
            for event, path in available.items()
            if path is None
        ]
        missing_text = (
            "Ausentes ou inválidos: " + ", ".join(missing_labels)
            if missing_labels
            else "Todos os sons estão disponíveis."
        )
        self.sound_availability_label = ttkb.Label(
            frame,
            text=missing_text,
            wraplength=760,
            justify="left",
            bootstyle="warning" if missing_labels else "success",
        )
        self.sound_availability_label.pack(anchor="w", pady=(2, 4))
        self.sound_preview_status_label = ttkb.Label(
            frame,
            text="Selecione um evento para ouvir uma prévia.",
            wraplength=760,
            justify="left",
        )
        self.sound_preview_status_label.pack(anchor="w", pady=(2, 4))

        ttkb.Label(
            frame,
            text=(
                "O volume é controlado pelo Windows. A reprodução assíncrona "
                "nativa não oferece volume individual; o aplicativo não altera "
                "o mixer do sistema."
            ),
            wraplength=760,
            justify="left",
        ).pack(anchor="w", pady=(4, 0))

    def on_sound_effects_toggled(self):
        enabled = self.sound_effects_enabled_var.get()
        try:
            self.config_mgr.set("sound_effects_enabled", enabled)
            update_status(
                self.status_bar,
                "Efeitos sonoros ativados."
                if enabled
                else "Efeitos sonoros desativados.",
            )
        except Exception as error:
            self.sound_effects_enabled_var.set(
                self.config_mgr.get("sound_effects_enabled", True)
            )
            messagebox.showerror(
                "Erro",
                f"Não foi possível salvar a preferência de áudio:\n{error}",
                parent=self.tab_frame,
            )

    def preview_sound(self):
        event = self._sound_event_by_label.get(self.sound_preview_var.get())
        if event is None:
            self.sound_preview_status_label.configure(
                text="Selecione um evento sonoro válido.",
                bootstyle="warning",
            )
            return
        if self.sound_manager is None:
            self.sound_preview_status_label.configure(
                text=f"Áudio indisponível: {self.sound_manager_error}",
                bootstyle="warning",
            )
            return
        if not self.config_mgr.get("sound_effects_enabled", True):
            self.sound_preview_status_label.configure(
                text="Ative os efeitos sonoros para reproduzir a prévia.",
                bootstyle="warning",
            )
            return
        manager = self.sound_manager
        if manager.play(event):
            path = manager.resolve(event)
            self.sound_preview_status_label.configure(
                text=(
                    f"Prévia: {SoundManager.EVENT_LABELS[event]}"
                    + (f" ({path.name})." if path is not None else ".")
                ),
                bootstyle="success",
            )
        else:
            self.sound_preview_status_label.configure(
                text=manager.last_error or "Som indisponível.",
                bootstyle="warning",
            )

    # =========================================================================
    # 1. SEÇÃO DE APARÊNCIA
    # =========================================================================
    def create_appearance_section(self, parent):
        """Seção 1: Tema Claro/Escuro e Preferências Visuais"""
        frame = ttkb.LabelFrame(
            parent,
            text="🎨 Aparência e Temas",
            bootstyle="primary",
            padding=15,
        )
        frame.pack(fill="x", expand=True, pady=(0, 15))

        # Descrição
        ttkb.Label(
            frame,
            text="Escolha claro ou escuro independentemente do estilo visual:",
            font=("Segoe UI", 9),
        ).pack(anchor="w", pady=(0, 10))

        # Seletor de Tema Windows 7 Aero
        theme_row = ttkb.Frame(frame)
        theme_row.pack(fill="x", pady=5)

        ttkb.Label(
            theme_row,
            text="Modo de Cores:",
            font=("Segoe UI", 10, "bold"),
            width=18,
        ).pack(side="left")

        # Radio button Claro
        rb_light = ttkb.Radiobutton(
            theme_row,
            text="☀️ Claro",
            value=ThemeManager.THEME_LIGHT,
            variable=self.theme_var,
            command=self.on_theme_changed,
            bootstyle="primary",
        )
        rb_light.pack(side="left", padx=(0, 20))

        # Radio button Escuro
        rb_dark = ttkb.Radiobutton(
            theme_row,
            text="🌙 Escuro",
            value=ThemeManager.THEME_DARK,
            variable=self.theme_var,
            command=self.on_theme_changed,
            bootstyle="primary",
        )
        rb_dark.pack(side="left")

        # Tamanho dos elementos / fonte
        font_row = ttkb.Frame(frame)
        font_row.pack(fill="x", pady=8)

        ttkb.Label(
            font_row,
            text="Tamanho do Texto:",
            font=("Segoe UI", 10, "bold"),
            width=18,
        ).pack(side="left")

        font_combo = ttkb.Combobox(
            font_row,
            textvariable=self.font_size_var,
            values=["normal", "large"],
            state="readonly",
            width=18,
        )
        font_combo.pack(side="left", padx=(0, 15))
        font_combo.bind("<<ComboboxSelected>>", self.on_font_size_changed)

        # Densidade visual da interface
        density_row = ttkb.Frame(frame)
        density_row.pack(fill="x", pady=5)

        ttkb.Label(
            density_row,
            text="Densidade Visual:",
            font=("Segoe UI", 10, "bold"),
            width=18,
        ).pack(side="left")

        density_combo = ttkb.Combobox(
            density_row,
            textvariable=self.density_var,
            values=["compact", "normal", "comfortable"],
            state="readonly",
            width=18,
        )
        density_combo.pack(side="left")
        density_combo.bind("<<ComboboxSelected>>", self.on_density_changed)

    # =========================================================================
    # 2. SEÇÃO DE INTERFACE
    # =========================================================================
    def create_interface_section(self, parent):
        """Seção 2: Tamanho dos Elementos e Apresentação"""
        frame = ttkb.LabelFrame(
            parent,
            text="🖥️ Interface e Apresentação",
            bootstyle="info",
            padding=15,
        )
        frame.pack(fill="x", expand=True, pady=(0, 15))

        ttkb.Checkbutton(
            frame,
            text="Exibir barra de status inferior com informações e contadores",
            variable=self.show_status_bar_var,
            command=self._toggle_status_bar,
            bootstyle="info",
        ).pack(anchor="w", pady=4)

        ttkb.Checkbutton(
            frame,
            text="Solicitar confirmação ao fechar o programa",
            variable=self.confirm_on_exit_var,
            bootstyle="info",
        ).pack(anchor="w", pady=4)

        ttkb.Checkbutton(
            frame,
            text="Ocultar senhas por padrão na visualização de detalhes (máscara de proteção)",
            variable=self.mask_passwords_var,
            bootstyle="info",
        ).pack(anchor="w", pady=4)

    # =========================================================================
    # 3. SEÇÃO GERAL
    # =========================================================================
    def create_general_section(self, parent):
        """Seção 3: Comportamento e Preferências do Aplicativo"""
        frame = ttkb.LabelFrame(
            parent,
            text="⚙️ Comportamento Geral",
            bootstyle="secondary",
            padding=15,
        )
        frame.pack(fill="x", expand=True, pady=(0, 15))

        ttkb.Checkbutton(
            frame,
            text="Criar cópia de segurança (backup automático) ao salvar ou modificar entradas",
            variable=self.auto_backup_var,
            bootstyle="primary",
        ).pack(anchor="w", pady=4)

        # Tempo da área de transferência
        clip_row = ttkb.Frame(frame)
        clip_row.pack(fill="x", pady=6)

        ttkb.Label(
            clip_row,
            text="Limpar área de transferência:",
            font=("Segoe UI", 10, "bold"),
            width=26,
        ).pack(side="left")

        clip_options = [
            ("Desativado", 0),
            ("Após 15 segundos", 15),
            ("Após 30 segundos", 30),
            ("Após 60 segundos", 60),
        ]
        clip_combo = ttkb.Combobox(
            clip_row,
            values=[opt[0] for opt in clip_options],
            state="readonly",
            width=22,
        )
        # Mapear valor atual para texto correspondente
        curr_val = self.clipboard_timeout_var.get()
        matched_text = next((opt[0] for opt in clip_options if opt[1] == curr_val), "Após 30 segundos")
        clip_combo.set(matched_text)

        def on_clip_changed(e):
            selected = clip_combo.get()
            for text, seconds in clip_options:
                if text == selected:
                    self.clipboard_timeout_var.set(seconds)
                    break

        clip_combo.bind("<<ComboboxSelected>>", on_clip_changed)
        clip_combo.pack(side="left")

        ttkb.Checkbutton(
            frame,
            text="Exibir notificações visuais de status e confirmações de ações",
            variable=self.notify_actions_var,
            bootstyle="primary",
        ).pack(anchor="w", pady=4)

        ttkb.Checkbutton(
            frame,
            text="Iniciar o FortiCore Sentinel minimizado",
            variable=self.start_minimized_var,
            bootstyle="primary",
        ).pack(anchor="w", pady=4)

    # =========================================================================
    # 4. SEÇÃO DE SEGURANÇA E PRIVACIDADE
    # =========================================================================
    def create_security_privacy_section(self, parent):
        """Seção 4: Configurações de Segurança e Privacidade"""
        frame = ttkb.LabelFrame(
            parent,
            text="🔒 Segurança e Privacidade",
            bootstyle="success",
            padding=15,
        )
        frame.pack(fill="x", expand=True, pady=(0, 15))

        # Bloqueio automático por inatividade
        lock_row = ttkb.Frame(frame)
        lock_row.pack(fill="x", pady=6)

        ttkb.Label(
            lock_row,
            text="Trancar cofre por inatividade:",
            font=("Segoe UI", 10, "bold"),
            width=26,
        ).pack(side="left")

        lock_options = [
            ("Desativado", 0),
            ("Após 5 minutos", 5),
            ("Após 15 minutos", 15),
            ("Após 30 minutos", 30),
        ]
        lock_combo = ttkb.Combobox(
            lock_row,
            values=[opt[0] for opt in lock_options],
            state="readonly",
            width=22,
        )
        curr_lock = self.auto_lock_var.get()
        matched_lock = next((opt[0] for opt in lock_options if opt[1] == curr_lock), "Após 15 minutos")
        lock_combo.set(matched_lock)

        def on_lock_changed(e):
            selected = lock_combo.get()
            for text, minutes in lock_options:
                if text == selected:
                    self.auto_lock_var.set(minutes)
                    break

        lock_combo.bind("<<ComboboxSelected>>", on_lock_changed)
        lock_combo.pack(side="left")

        ttkb.Checkbutton(
            frame,
            text="Trancar cofre automaticamente ao minimizar a janela",
            variable=self.lock_on_minimize_var,
            bootstyle="success",
        ).pack(anchor="w", pady=4)

        ttkb.Checkbutton(
            frame,
            text="Limpar termo de busca ao alternar abas ou fechar detalhes",
            variable=self.clear_search_var,
            bootstyle="success",
        ).pack(anchor="w", pady=4)

        # Botões de operações de segurança (sem alterar mecanismos)
        sec_btns = ttkb.Frame(frame)
        sec_btns.pack(fill="x", pady=(10, 0))

        test_2fa_btn = ttkb.Button(
            sec_btns,
            text="🛡️ Testar Autenticação 2FA",
            command=self.test_2fa_action,
            bootstyle="success-outline",
            width=24,
        )
        test_2fa_btn.pack(side="left", padx=(0, 10))

        reset_2fa_btn = ttkb.Button(
            sec_btns,
            text="🔑 Reconfigurar 2FA",
            command=self.reset_2fa_action,
            bootstyle="warning-outline",
            width=20,
        )
        reset_2fa_btn.pack(side="left")

    # =========================================================================
    # BARRA DE AÇÕES INFERIOR
    # =========================================================================
    def create_actions_bar(self, parent):
        """Barra de ações para salvar preferências e restaurar padrões"""
        bar = ttkb.Frame(parent, padding=(0, 10))
        bar.pack(fill="x", expand=True)

        save_btn = ttkb.Button(
            bar,
            text="💾 Salvar Preferências",
            command=self.save_all_settings,
            bootstyle="primary",
            width=22,
        )
        save_btn.pack(side="left", padx=(0, 10))

        reset_btn = ttkb.Button(
            bar,
            text="🔄 Restaurar Padrões",
            command=self.reset_to_defaults,
            bootstyle="secondary-outline",
            width=20,
        )
        reset_btn.pack(side="left", padx=(0, 10))

        clear_cache_btn = ttkb.Button(
            bar,
            text="🗑️ Limpar Cache",
            command=self.clear_cache,
            bootstyle="danger-outline",
            width=16,
        )
        clear_cache_btn.pack(side="right")

    # =========================================================================
    # HANDLERS E OPERAÇÕES
    # =========================================================================
    def on_theme_changed(self):
        """Applies the selected light/dark mode without changing the visual style."""
        selected_theme = self.theme_var.get()
        try:
            self.tm.apply_theme(selected_theme)
            if self.main_window_ref is not None:
                self.main_window_ref.apply_runtime_preferences()
            self._refresh_style_previews()
            update_status(
                self.status_bar,
                f"Tema alterado para: "
                f"{self.tm.THEME_DISPLAY_NAMES.get(selected_theme, selected_theme)}",
            )
        except Exception as error:
            self.theme_var.set(self.tm.get_current_theme())
            messagebox.showerror(
                "Erro",
                f"Não foi possível aplicar o tema:\n{error}",
                parent=self.tab_frame,
            )

    def on_visual_style_changed(self):
        selected_style = self.visual_style_var.get()
        try:
            self.tm.apply_visual_style(selected_style)
            if self.main_window_ref is not None:
                self.main_window_ref.apply_runtime_preferences()
            self._refresh_style_previews()
            update_status(
                self.status_bar,
                f"Estilo visual aplicado: "
                f"{self.tm.VISUAL_STYLE_NAMES[selected_style]}.",
            )
        except Exception as error:
            self.visual_style_var.set(self.tm.get_visual_style())
            messagebox.showerror(
                "Erro",
                f"Não foi possível aplicar o estilo visual:\n{error}",
                parent=self.tab_frame,
            )

    def _refresh_style_previews(self):
        for visual_style in self.style_preview_canvases:
            self._draw_style_preview(visual_style)

    def on_font_size_changed(self, event=None):
        self._apply_visual_preference(
            "font_size", self.font_size_var.get(), self.font_size_var
        )

    def on_density_changed(self, event=None):
        self._apply_visual_preference(
            "ui_density", self.density_var.get(), self.density_var
        )

    def _apply_visual_preference(self, key, value, variable=None):
        try:
            self.config_mgr.set(key, value)
            if self.main_window_ref is not None:
                self.main_window_ref.apply_runtime_preferences()
            update_status(self.status_bar, "Preferência visual aplicada.")
            return True
        except Exception as error:
            if variable is not None:
                variable.set(self.config_mgr.get(key))
            messagebox.showerror(
                "Erro",
                f"Não foi possível aplicar a preferência visual:\n{error}",
                parent=self.tab_frame,
            )
            return False

    def _toggle_status_bar(self):
        """Exibe ou oculta a barra de status de acordo com a preferência"""
        show = self.show_status_bar_var.get()
        if not self._apply_visual_preference(
            "show_status_bar", show, self.show_status_bar_var
        ):
            return
        if hasattr(self.status_bar, "status_bar"):
            if show:
                self.status_bar.status_bar.pack(side="bottom", fill="x")
            else:
                self.status_bar.status_bar.pack_forget()

    def save_all_settings(self):
        """Salva todas as configurações de forma centralizada e permanente"""
        try:
            cfg = self.config_mgr

            cfg.update(
                {
                    "theme": self.theme_var.get(),
                    "visual_style": self.visual_style_var.get(),
                    "font_size": self.font_size_var.get(),
                    "ui_density": self.density_var.get(),
                    "show_status_bar": self.show_status_bar_var.get(),
                    "confirm_on_exit": self.confirm_on_exit_var.get(),
                    "mask_passwords_by_default": self.mask_passwords_var.get(),
                    "auto_backup": self.auto_backup_var.get(),
                    "auto_clear_clipboard_seconds": self.clipboard_timeout_var.get(),
                    "notify_actions": self.notify_actions_var.get(),
                    "sound_effects_enabled": self.sound_effects_enabled_var.get(),
                    "start_minimized": self.start_minimized_var.get(),
                    "auto_lock_minutes": self.auto_lock_var.get(),
                    "lock_on_minimize": self.lock_on_minimize_var.get(),
                    "clear_search_on_close": self.clear_search_var.get(),
                }
            )
            if self.main_window_ref is not None:
                self.main_window_ref.apply_runtime_preferences()

            update_status(self.status_bar, "Preferências salvas com sucesso.")
            show_info(
                "Configurações Salvas",
                "Todas as configurações foram salvas com sucesso!",
                parent=self.tab_frame,
            )

        except Exception as e:
            messagebox.showerror(
                "Erro",
                f"Erro ao salvar configurações:\n{e}",
                parent=self.tab_frame,
            )

    def reset_to_defaults(self):
        """Restaura todas as configurações para os padrões de fábrica"""
        if messagebox.askyesno(
            "Restaurar Padrões",
            "Deseja restaurar todas as configurações para os padrões originais do Windows 7 Aero?",
            parent=self.tab_frame,
        ):
            try:
                self.config_mgr.reset_to_defaults()
                if self.main_window_ref is not None:
                    self.main_window_ref.apply_runtime_preferences()
                else:
                    self.tm.apply_theme(ThemeManager.THEME_LIGHT)
                self._init_variables()
                self._refresh_style_previews()
                self._toggle_status_bar()
                update_status(
                    self.status_bar,
                    "Configurações restauradas para o padrão."
                )
                show_info(
                    "Padrões Restaurados",
                    "As configurações foram restauradas com sucesso!",
                    parent=self.tab_frame,
                )
            except Exception as e:
                messagebox.showerror(
                    "Erro",
                    f"Erro ao restaurar configurações:\n{e}",
                    parent=self.tab_frame,
                )

    def clear_cache(self):
        """Limpa arquivos temporários e cache da aplicação"""
        try:
            cache_path = os.path.join(get_pasta_cofre(), "cache")
            if os.path.exists(cache_path):
                shutil.rmtree(cache_path)
            update_status(self.status_bar, "Cache temporário limpo.")
            show_info(
                "Cache Limpo",
                "Os arquivos temporários foram limpos com sucesso!",
                parent=self.tab_frame,
            )
        except Exception as e:
            messagebox.showerror(
                "Erro",
                f"Erro ao limpar cache:\n{e}",
                parent=self.tab_frame,
            )

    def test_2fa_action(self):
        """Abre teste de validação do código 2FA"""
        try:
            from assets.autenticacao_2fa import verificar_apenas_2fa

            if verificar_apenas_2fa(self.tab_frame, forcar=True):
                show_info(
                    "2FA Validado",
                    "Autenticação de 2 Fatores validada com sucesso!",
                    parent=self.tab_frame,
                )
            else:
                messagebox.showwarning(
                    "2FA",
                    "Verificação 2FA não foi concluída.",
                    parent=self.tab_frame,
                )
        except Exception as e:
            messagebox.showerror("Erro 2FA", f"Erro no teste do 2FA:\n{e}", parent=self.tab_frame)

    def reset_2fa_action(self):
        """Reconfigura o autenticador 2FA"""
        if messagebox.askyesno(
            "Reconfigurar 2FA",
            "Deseja realmente reconfigurar a chave 2FA?\nVocê precisará escanear um novo QR Code.",
            parent=self.tab_frame,
        ):
            try:
                from assets.autenticacao_2fa import resetar_configuracao

                resetar_configuracao()
                show_info(
                    "2FA Reconfigurado",
                    "Chave 2FA resetada. Configure novamente na próxima abertura.",
                    parent=self.tab_frame,
                )
            except Exception as e:
                messagebox.showerror("Erro 2FA", f"Erro ao resetar 2FA:\n{e}", parent=self.tab_frame)
