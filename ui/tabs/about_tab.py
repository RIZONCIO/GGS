"""
FortiCore Sentinel - Aba Sobre com Identidade Windows 7 Aero
"""

import tkinter as tk
import ttkbootstrap as ttkb
from ttkbootstrap.constants import *
from ui.theme_manager import center_window
from utils.url_handler import open_safe_url
from ui.components.scrollable_frame import ScrollableFrame


class AboutTab:
    def __init__(self, notebook):
        """Inicializa a aba sobre"""
        self.notebook = notebook

    def create(self):
        """Cria a aba sobre com layout rolável responsivo"""
        self.tab_frame = ttkb.Frame(self.notebook)
        self.notebook.add(self.tab_frame, text="ℹ️ Sobre")

        # Container com rolagem responsiva
        scroll = ScrollableFrame(self.tab_frame)
        scroll.pack(fill="both", expand=True, padx=15, pady=12)
        content_frame = scroll.content

        self.create_header(content_frame)
        self.create_features_info(content_frame)
        self.create_technical_info(content_frame)
        self.create_action_buttons(content_frame)

    def create_header(self, parent):
        """Cria cabeçalho da aba"""
        header_box = ttkb.Frame(parent)
        header_box.pack(fill="x", pady=(5, 15))

        title_label = ttkb.Label(
            header_box,
            text="🛡️ FortiCore Sentinel",
            font=("Segoe UI", 22, "bold"),
            bootstyle="primary",
        )
        title_label.pack(anchor="center", pady=(0, 4))

        version_label = ttkb.Label(
            header_box,
            text="Versão 1.0 Beta — Experiência Windows 7/XP",
            font=("Segoe UI", 11, "bold"),
            bootstyle="secondary",
        )
        version_label.pack(anchor="center", pady=(0, 4))

        description_label = ttkb.Label(
            header_box,
            text="Cofre KeePass .kdbx Criptografado com 2FA & Gerador de Senhas Seguras",
            font=("Segoe UI", 10, "italic"),
        )
        description_label.pack(anchor="center")

    def create_features_info(self, parent):
        """Cria informações de recursos"""
        features_frame = ttkb.LabelFrame(
            parent, text="🚀 Recursos Principais", padding=15
        )
        features_frame.pack(fill="x", expand=True, pady=(0, 15))

        features_text = """🔐 Recursos de Segurança e Integridade:
• Banco de Dados KeePass (.kdbx) — Padrão internacional de segurança
• Criptografia AES-256 com derivação de chaves Argon2 KDF
• Assinatura digital e verificação estrita de integridade HMAC-SHA256
• Autenticação de dois fatores (2FA / TOTP) integrada
• Geração criptográfica segura de senhas por entropia do sistema operacional

💡 Experiência do Usuário e Interface:
• Identidade visual clássica inspirada no Windows 7 Aero (Temas Claro e Escuro)
• Cadastro flexível de credenciais: Login, Documentos, Finanças, Licenças e Notas Seguras
• Suporte completo a campos personalizados com proteção criptográfica KeePass
• Hyperlinks clicáveis com validação segura de protocolos (HTTP/HTTPS)
• Configurações unificadas e centralizadas de Aparência, Interface, Geral e Segurança
• Catálogo Telefônico e Armazém de Imagens armazenados no KeePass
• Dimensionamento adaptativo de janelas, compatível com altas escalas de exibição (DPI)"""

        features_label = ttkb.Label(
            features_frame, text=features_text, font=("Segoe UI", 9), justify="left"
        )
        features_label.pack(anchor="w")

    def create_technical_info(self, parent):
        """Cria informações técnicas"""
        tech_frame = ttkb.LabelFrame(parent, text="⚙️ Informações Técnicas", padding=15)
        tech_frame.pack(fill="x", expand=True, pady=(0, 15))

        tech_text = """🛠️ Tecnologias e Padrões:
• Python 3.13 com ttkbootstrap e Tkinter
• PyKeePass para manipulação nativa de bancos KDBX v4
• Cryptography e Argon2-cffi para operações criptográficas
• PyOTP para autenticação TOTP (RFC 6238)
• HMAC-SHA256 para controle antiadulteração
• Compatibilidade total com KeePass 2.x e KeePassXC"""

        tech_label = ttkb.Label(
            tech_frame, text=tech_text, font=("Consolas", 9), justify="left"
        )
        tech_label.pack(anchor="w")

    def create_action_buttons(self, parent):
        """Cria botões de ação e links externos"""
        buttons_frame = ttkb.Frame(parent)
        buttons_frame.pack(fill="x", pady=(5, 10))

        # Linha 1
        row1_frame = ttkb.Frame(buttons_frame)
        row1_frame.pack(fill="x", pady=(0, 8))

        github_btn = ttkb.Button(
            row1_frame,
            text="🐙 GitHub",
            command=self.open_github,
            bootstyle="primary-outline",
            width=16,
        )
        github_btn.pack(side="left", padx=(0, 10))

        keepass_btn = ttkb.Button(
            row1_frame,
            text="🔧 Site Oficial KeePass",
            command=self.open_keepass_site,
            bootstyle="success-outline",
            width=22,
        )
        keepass_btn.pack(side="left", padx=(0, 10))

        docs_btn = ttkb.Button(
            row1_frame,
            text="📖 Documentação",
            command=self.open_documentation,
            bootstyle="info-outline",
            width=18,
        )
        docs_btn.pack(side="left")

        # Linha 2
        row2_frame = ttkb.Frame(buttons_frame)
        row2_frame.pack(fill="x")

        license_btn = ttkb.Button(
            row2_frame,
            text="📄 Licença de Uso",
            command=self.show_license,
            bootstyle="warning-outline",
            width=18,
        )
        license_btn.pack(side="left", padx=(0, 10))

        support_btn = ttkb.Button(
            row2_frame,
            text="💬 Ajuda e Suporte",
            command=self.show_support,
            bootstyle="danger-outline",
            width=18,
        )
        support_btn.pack(side="left")

    def open_github(self):
        """Abre página do GitHub de forma segura"""
        open_safe_url("https://github.com", parent_window=self.tab_frame)

    def open_documentation(self):
        """Abre documentação oficial"""
        open_safe_url("https://keepass.info/help/base/index.html", parent_window=self.tab_frame)

    def open_keepass_site(self):
        """Abre site oficial do KeePass"""
        open_safe_url("https://keepass.info", parent_window=self.tab_frame)

    def show_license(self):
        """Mostra informações de licença em diálogo centralizado"""
        win = ttkb.Toplevel(self.tab_frame)
        win.title("📄 Licença — FortiCore Sentinel")
        win.minsize(500, 360)
        center_window(win, 620, 440, parent=self.tab_frame)
        win.transient(self.tab_frame.winfo_toplevel())
        win.grab_set()

        main_frame = ttkb.Frame(win, padding=15)
        main_frame.pack(fill="both", expand=True)

        ttkb.Label(
            main_frame,
            text="📄 Termos de Licença e Uso",
            font=("Segoe UI", 13, "bold"),
            bootstyle="warning",
        ).pack(anchor="w", pady=(0, 10))

        text_frame = ttkb.Frame(main_frame)
        text_frame.pack(fill="both", expand=True, pady=(0, 10))

        lic_text = tk.Text(
            text_frame, font=("Consolas", 9), wrap="word", padx=8, pady=8
        )
        scrollbar = ttkb.Scrollbar(
            text_frame, orient="vertical", command=lic_text.yview
        )
        lic_text.configure(yscrollcommand=scrollbar.set)

        content = """MIT License

Copyright (c) 2025-2026 FortiCore Sentinel

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE."""

        lic_text.insert("1.0", content)
        lic_text.configure(state="disabled")

        lic_text.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        ttkb.Button(
            main_frame, text="Fechar", command=win.destroy, bootstyle="secondary", width=12
        ).pack(side="right")

    def show_support(self):
        """Mostra informações de suporte em diálogo centralizado"""
        win = ttkb.Toplevel(self.tab_frame)
        win.title("💬 Ajuda e Suporte — FortiCore Sentinel")
        win.minsize(500, 400)
        center_window(win, 580, 480, parent=self.tab_frame)
        win.transient(self.tab_frame.winfo_toplevel())
        win.grab_set()

        main_frame = ttkb.Frame(win, padding=15)
        main_frame.pack(fill="both", expand=True)

        ttkb.Label(
            main_frame,
            text="💬 Ajuda, Suporte e Dúvidas",
            font=("Segoe UI", 13, "bold"),
            bootstyle="primary",
        ).pack(anchor="w", pady=(0, 10))

        scroll = ScrollableFrame(main_frame)
        scroll.pack(fill="both", expand=True, pady=(0, 10))
        content = scroll.content

        faq_frame = ttkb.LabelFrame(content, text="❓ Perguntas Frequentes", padding=12)
        faq_frame.pack(fill="x", expand=True, pady=(0, 10))

        faq_text = """🔐 O que acontece se eu esquecer a senha mestre?
As credenciais são protegidas com criptografia de ponta a ponta sem chave mestra armazenada em texto puro. Caso perca a senha, seus dados não podem ser descriptografados. Recomendamos sempre manter um backup do cofre em local seguro.

🌐 Os links cadastrados são abertos automaticamente?
Não. Por segurança, links web só são abertos quando você clicar explicitamente no botão ou hyperlink correspondente, passando por validação de protocolo HTTP/HTTPS.

🗂️ Posso abrir meu arquivo .kdbx em outros programas?
Sim! O FortiCore Sentinel gera bancos compatíveis com os padrões oficiais KeePass e KeePassXC."""

        ttkb.Label(
            faq_frame, text=faq_text, font=("Segoe UI", 9), justify="left"
        ).pack(anchor="w")

        btn_box = ttkb.Frame(main_frame)
        btn_box.pack(fill="x")

        ttkb.Button(
            btn_box, text="Fechar", command=win.destroy, bootstyle="secondary", width=12
        ).pack(side="right")
