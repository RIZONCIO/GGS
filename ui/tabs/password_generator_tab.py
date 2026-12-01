"""
FortiCore Sentinel - Aba do Gerador de Senhas com Identidade Windows 7 Aero
"""

import tkinter as tk
import ttkbootstrap as ttkb
from ttkbootstrap.constants import *
import assets.gerador_de_senha as gerador_de_senha
from core.keepass_manager import KeePassManager
from assets.autenticacao_2fa import verificar_apenas_2fa
from ui.theme_manager import ThemeManager
from ui.components.scrollable_frame import ScrollableFrame
from utils.clipboard_manager import ClipboardManager
from utils.config_manager import ConfigManager
from utils.notifications import messagebox, play_sound, show_info, update_status


class PasswordGeneratorTab:
    def __init__(
        self, notebook, status_bar, keepass_manager=None, clipboard_manager=None
    ):
        """Inicializa a aba do gerador de senhas"""
        self.notebook = notebook
        self.status_bar = status_bar
        self.keepass_manager = (
            keepass_manager if keepass_manager is not None else KeePassManager()
        )
        self.clipboard_manager = clipboard_manager or ClipboardManager(
            notebook.winfo_toplevel(), ConfigManager.get_instance()
        )
        self.tm = ThemeManager.get_instance()

        # Variáveis
        self.senha_gerada = tk.StringVar()
        self.keyword_var = tk.StringVar()
        self.custom_password_var = tk.BooleanVar(value=True)
        self.uppercase_var = tk.BooleanVar(value=True)
        self.lowercase_var = tk.BooleanVar(value=True)
        self.numbers_var = tk.BooleanVar(value=True)
        self.symbols_var = tk.BooleanVar(value=True)
        self.remove_duplicates_var = tk.BooleanVar(value=False)
        self.password_length_var = tk.IntVar(value=16)
        self.mensagem_var = tk.StringVar()
        self.password_visible = False

    def create(self):
        """Cria a aba do gerador de senhas com container rolável responsivo"""
        self.tab_frame = ttkb.Frame(self.notebook)
        self.notebook.add(self.tab_frame, text="🔑 Gerador de Senhas")

        scroll = ScrollableFrame(self.tab_frame)
        scroll.pack(fill="both", expand=True, padx=12, pady=10)
        self.main_container = scroll.content

        # Layout responsivo em grid com 2 colunas
        self.main_container.columnconfigure(0, weight=1)
        self.main_container.columnconfigure(1, weight=1)

        self.create_left_panel()
        self.create_right_panel()

        # Gerar uma senha inicial para o usuário
        self.generate_password(notify_sound=False)

    def create_left_panel(self):
        """Cria o painel esquerdo com configurações"""
        self.left_frame = ttkb.LabelFrame(
            self.main_container,
            text="Configurações da Senha",
            bootstyle="primary",
            padding=16,
        )
        self.left_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 8), pady=5)

        self.create_keyword_section()
        self.create_customization_section()
        self.create_character_options()
        self.create_length_control()
        self.create_extra_options()
        self.create_generate_button()

    def create_keyword_section(self):
        """Cria seção da palavra-chave"""
        keyword_frame = ttkb.Frame(self.left_frame)
        keyword_frame.pack(fill="x", pady=(0, 12))

        ttkb.Label(
            keyword_frame,
            text="Palavra para incluir na senha (opcional):",
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor="w")

        self.keyword_entry = ttkb.Entry(
            keyword_frame,
            textvariable=self.keyword_var,
            font=("Segoe UI", 10),
        )
        self.keyword_entry.pack(fill="x", pady=(4, 0))
        ttkb.Label(
            keyword_frame,
            text="Uma palavra escolhida por você torna a senha menos imprevisível "
            "que uma senha totalmente aleatória.",
            wraplength=430,
            justify="left",
            bootstyle="warning",
        ).pack(anchor="w", pady=(5, 0))

    def create_customization_section(self):
        """Cria seção de personalização"""
        ttkb.Checkbutton(
            self.left_frame,
            text="Personalizar parâmetros da senha",
            variable=self.custom_password_var,
            bootstyle="primary",
        ).pack(anchor="w", pady=(0, 10))

    def create_character_options(self):
        """Cria opções de tipos de caracteres"""
        char_frame = ttkb.LabelFrame(
            self.left_frame, text="Conjunto de Caracteres", padding=12
        )
        char_frame.pack(fill="x", pady=(0, 12))

        options = [
            ("Maiúsculas (A-Z)", self.uppercase_var),
            ("Minúsculas (a-z)", self.lowercase_var),
            ("Números (0-9)", self.numbers_var),
            ("Símbolos especiais (!@#$%^&*)", self.symbols_var),
        ]

        for text, var in options:
            ttkb.Checkbutton(
                char_frame, text=text, variable=var, bootstyle="success"
            ).pack(anchor="w", pady=3)

    def create_length_control(self):
        """Cria controle de tamanho da senha"""
        length_frame = ttkb.Frame(self.left_frame)
        length_frame.pack(fill="x", pady=(0, 12))

        header_row = ttkb.Frame(length_frame)
        header_row.pack(fill="x")

        ttkb.Label(
            header_row, text="Comprimento da Senha:", font=("Segoe UI", 10, "bold")
        ).pack(side="left")

        self.length_label = ttkb.Label(
            header_row,
            text="16",
            font=("Segoe UI", 10, "bold"),
            bootstyle="primary",
        )
        self.length_label.pack(side="right")

        self.length_scale = ttkb.Scale(
            length_frame,
            from_=8,
            to=64,
            variable=self.password_length_var,
            bootstyle="primary",
            command=self.update_length_label,
        )
        self.length_scale.pack(fill="x", pady=(6, 0))

    def create_extra_options(self):
        """Cria opções extras"""
        ttkb.Checkbutton(
            self.left_frame,
            text="Evitar caracteres repetidos",
            variable=self.remove_duplicates_var,
            bootstyle="warning",
        ).pack(anchor="w", pady=(0, 12))

    def create_generate_button(self):
        """Cria botão de gerar"""
        generate_btn = ttkb.Button(
            self.left_frame,
            text="🎲 Gerar Nova Senha",
            command=self.generate_password,
            bootstyle="success",
            width=22,
        )
        generate_btn.pack(pady=5)

    def create_right_panel(self):
        """Cria o painel direito com resultado e indicadores"""
        self.right_frame = ttkb.LabelFrame(
            self.main_container,
            text="Senha Gerada & Segurança",
            bootstyle="info",
            padding=16,
        )
        self.right_frame.grid(row=0, column=1, sticky="nsew", padx=(8, 0), pady=5)

        self.create_password_display()
        self.create_strength_indicator()
        self.create_action_buttons()
        self.create_message_display()

    def create_password_display(self):
        """Cria display da senha com reveal toggle"""
        password_frame = ttkb.Frame(self.right_frame)
        password_frame.pack(fill="x", pady=(0, 15))

        self.password_entry = ttkb.Entry(
            password_frame,
            textvariable=self.senha_gerada,
            font=("Consolas", 12),
            state="readonly",
            show="*",
        )
        self.password_entry.pack(side="left", fill="x", expand=True)

        self.toggle_btn = ttkb.Button(
            password_frame,
            text="👁️",
            width=3,
            command=self.toggle_password_visibility,
            bootstyle="outline-secondary",
        )
        self.toggle_btn.pack(side="right", padx=(5, 0))

    def create_strength_indicator(self):
        """Cria indicador de força da senha"""
        strength_frame = ttkb.Frame(self.right_frame)
        strength_frame.pack(fill="x", pady=(0, 15))

        ttkb.Label(
            strength_frame, text="Entropia e Força:", font=("Segoe UI", 10, "bold")
        ).pack(anchor="w")

        self.strength_progress = ttkb.Progressbar(
            strength_frame, bootstyle="success", mode="determinate"
        )
        self.strength_progress.pack(fill="x", pady=(6, 4))

        self.strength_label = ttkb.Label(
            strength_frame, text="Avaliando...", font=("Segoe UI", 9)
        )
        self.strength_label.pack(anchor="w")

    def create_action_buttons(self):
        """Cria botões de ação"""
        action_frame = ttkb.Frame(self.right_frame)
        action_frame.pack(fill="x", pady=(5, 0))

        copy_btn = ttkb.Button(
            action_frame,
            text="📋 Copiar Senha",
            command=self.copy_password,
            bootstyle="info",
            width=15,
        )
        copy_btn.pack(side="left", padx=(0, 8))

        save_btn = ttkb.Button(
            action_frame,
            text="💾 Salvar no Cofre",
            command=self.save_to_vault,
            bootstyle="primary",
            width=18,
        )
        save_btn.pack(side="left")

    def create_message_display(self):
        """Cria display de mensagens"""
        self.message_label = ttkb.Label(
            self.right_frame,
            textvariable=self.mensagem_var,
            font=("Segoe UI", 9),
            bootstyle="success",
        )
        self.message_label.pack(pady=(12, 0))

    def update_length_label(self, value):
        """Atualiza o label do tamanho da senha"""
        self.length_label.config(text=str(int(float(value))))

    def generate_password(self, notify_sound=True):
        """Gera uma nova senha criptograficamente segura"""
        try:
            keyword = self.keyword_var.get()
            password = gerador_de_senha.generate_password(
                keyword,
                self.custom_password_var.get(),
                self.uppercase_var.get(),
                self.lowercase_var.get(),
                self.numbers_var.get(),
                self.symbols_var.get(),
                self.remove_duplicates_var.get(),
                self.password_length_var.get(),
            )

            self.senha_gerada.set(password)
            strength = self.calculate_password_strength(password)
            self.strength_progress["value"] = strength

            if strength < 40:
                self.strength_label.config(text="⚠️ Fraca — Aumente o tamanho e tipos de caracteres", bootstyle="danger")
                self.strength_progress.config(bootstyle="danger")
            elif strength < 70:
                self.strength_label.config(text="🔶 Média — Boa para contas comuns", bootstyle="warning")
                self.strength_progress.config(bootstyle="warning")
            elif strength < 90:
                self.strength_label.config(text="✅ Forte — Altamente recomendada", bootstyle="success")
                self.strength_progress.config(bootstyle="success")
            else:
                self.strength_label.config(text="🛡️ Excelente — Máxima entropia e proteção", bootstyle="info")
                self.strength_progress.config(bootstyle="info")

            self.mensagem_var.set("Nova senha gerada.")
            update_status(self.status_bar, "Nova senha gerada com segurança.")
            if notify_sound:
                play_sound("password_generated")

        except ValueError as error:
            self.senha_gerada.set("")
            self.strength_progress["value"] = 0
            self.strength_label.config(
                text="Revise o comprimento e os conjuntos de caracteres selecionados.",
                bootstyle="warning",
            )
            self.mensagem_var.set(str(error))
            messagebox.showwarning(
                "Não foi possível gerar a senha",
                str(error),
                parent=self.tab_frame,
            )
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao gerar senha: {e}", parent=self.tab_frame)

    def calculate_password_strength(self, password):
        """Calcula pontuação de força da senha"""
        if not password:
            return 0

        score = 0
        score += min(45, len(password) * 2.5)

        tipos = 0
        if any(c.islower() for c in password):
            tipos += 1
            score += 12
        if any(c.isupper() for c in password):
            tipos += 1
            score += 15
        if any(c.isdigit() for c in password):
            tipos += 1
            score += 15
        if any(c in "!@#$%^&*()_+-=[]{}|;:,.<>?/" for c in password):
            tipos += 1
            score += 18

        unique_chars = len(set(password))
        if unique_chars < len(password) * 0.7:
            score -= 10

        if len(password) >= 20 and tipos >= 3:
            score = 100

        return min(100, max(0, int(score)))

    def toggle_password_visibility(self):
        """Alterna visibilidade da senha"""
        if self.password_visible:
            self.password_entry.config(show="*")
            self.toggle_btn.config(text="👁️")
            self.password_visible = False
        else:
            self.password_entry.config(show="")
            self.toggle_btn.config(text="🔒")
            self.password_visible = True

    def copy_password(self):
        """Copia senha para área de transferência"""
        password = self.senha_gerada.get()
        if password:
            self.clipboard_manager.copy(password, sensitive=True)
            self.mensagem_var.set("Senha copiada!")
            update_status(self.status_bar, "Senha copiada para a área de transferência.")
        else:
            messagebox.showwarning("Aviso", "Nenhuma senha gerada para copiar!", parent=self.tab_frame)

    def save_to_vault(self):
        """Salva a senha gerada no cofre KeePass com 2FA"""
        password = self.senha_gerada.get()
        if not password:
            messagebox.showwarning("Aviso", "Gere uma senha primeiro!", parent=self.tab_frame)
            return

        title = self.keyword_var.get().strip()
        if not title:
            title = f"Senha Gerada ({len(password)} caracteres)"

        try:
            # Validação 2FA
            if not verificar_apenas_2fa(self.tab_frame):
                return

            success = self.keepass_manager.add_entry(
                title=title,
                username="",
                password=password,
                notes=f"Gerada pelo FortiCore Sentinel\nComprimento: {len(password)} caracteres",
                custom_properties={"entry_type": "login"},
            )

            if success:
                self.mensagem_var.set("Senha salva no cofre!")
                update_status(
                    self.status_bar, f"Entrada '{title}' salva no cofre KeePass."
                )
                show_info(
                    "Sucesso",
                    f"A senha foi salva com sucesso no cofre com o título:\n'{title}'",
                    parent=self.tab_frame,
                    sound_event="entry_saved",
                )
            else:
                messagebox.showerror("Erro", "Falha ao gravar no cofre KeePass.", parent=self.tab_frame)

        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao salvar no cofre: {e}", parent=self.tab_frame)
