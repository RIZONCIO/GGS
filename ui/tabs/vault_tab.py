"""
FortiCore Sentinel - Aba do Cofre KeePass
Cadastro flexível de informações pessoais e digitais, modelos estruturados,
campos personalizados com proteção criptográfica KeePass e links clicáveis.
"""

import tkinter as tk
from tkinter import ttk, filedialog
import ttkbootstrap as ttkb
from ttkbootstrap.constants import *
from datetime import datetime

from core.keepass_manager import KeePassManager
from assets.autenticacao_2fa import verificar_apenas_2fa
from ui.theme_manager import ThemeManager, center_window
from utils.url_handler import open_safe_url, normalize_and_validate_url
from utils.config_manager import ConfigManager
from utils.clipboard_manager import ClipboardManager
from utils.notifications import messagebox, show_info, update_status
from ui.components.scrollable_frame import ScrollableFrame

# Modelos de Entrada Disponíveis
ENTRY_TEMPLATES = {
    "login": {
        "name": "🌐 Login e Contas",
        "icon": "🌐",
        "description": "Sites, serviços web, redes sociais e e-mails.",
        "default_title_hint": "Ex: Google, GitHub, Netflix",
        "fields": [
            ("username", "Usuário / E-mail:", "usuario@exemplo.com", False, "username"),
            ("password", "Senha:", "••••••••", True, "password"),
            ("url", "Website / URL:", "https://exemplo.com", False, "url"),
        ],
    },
    "document": {
        "name": "🪪 Documentos Pessoais",
        "icon": "🪪",
        "description": "Documentos de identificação, CPF, CNPJ e certidões.",
        "default_title_hint": "Ex: Meu CPF, CNH Digital, CNPJ Empresa",
        "fields": [
            ("full_name", "Nome Completo / Razão Social:", "Nome do titular", False, "username"),
            ("cpf", "CPF:", "000.000.000-00", False, "custom"),
            ("rg", "RG / Órgão Emissor:", "00.000.000-0 SSP", False, "custom"),
            ("cnpj", "CNPJ (se aplicável):", "00.000.000/0001-00", False, "custom"),
            ("doc_date", "Data de Emissão / Validade:", "DD/MM/AAAA", False, "custom"),
            ("url", "Portal de Consulta / Órgão:", "https://gov.br", False, "url"),
        ],
    },
    "finance": {
        "name": "💳 Informações Financeiras",
        "icon": "💳",
        "description": "Cartões de crédito/débito, contas bancárias e PIX.",
        "default_title_hint": "Ex: Cartão Nubank, Conta Itaú, Chave PIX",
        "fields": [
            ("institution", "Banco / Instituição:", "Ex: Nubank, Inter, Itaú", False, "username"),
            ("card_holder", "Nome do Titular:", "Nome impresso no cartão", False, "custom"),
            ("account_num", "Número do Cartão / Conta:", "0000 0000 0000 0000", False, "custom"),
            ("expiration", "Validade (MM/AA):", "MM/AA", False, "custom"),
            ("cvv", "CVV / Código de Segurança:", "•••", True, "custom"),
            ("password", "Senha / PIN do Cartão:", "••••", True, "password"),
            ("pix_key", "Chave PIX:", "Chave PIX", False, "custom"),
            ("url", "Internet Banking / Portal:", "https://banco.com.br", False, "url"),
        ],
    },
    "license": {
        "name": "🔑 Chaves de Acesso e Licenças",
        "icon": "🔑",
        "description": "Licenças de software, tokens de API, SSH e códigos 2FA.",
        "default_title_hint": "Ex: Licença Windows, OpenAI API Key, Token SSH",
        "fields": [
            ("license_key", "Chave / Token / Licença:", "XXXXX-XXXXX-XXXXX", True, "password"),
            ("username", "E-mail / Usuário Associado:", "usuario@exemplo.com", False, "username"),
            ("expiration", "Data de Expiração:", "DD/MM/AAAA ou Vitalícia", False, "custom"),
            ("url", "Portal do Serviço / Docs:", "https://api.exemplo.com", False, "url"),
        ],
    },
    "secure_note": {
        "name": "📝 Notas Seguras e Outros",
        "icon": "📝",
        "description": "Segredos pessoais, anotações protegidas e dados livres.",
        "default_title_hint": "Ex: Senha do Wi-Fi, Segredos Pessoais",
        "fields": [
            ("username", "Identificador / Referência (opcional):", "Identificador", False, "username"),
            ("password", "Código / Segredo Principal (opcional):", "••••", True, "password"),
            ("url", "Website / Link de Apoio (opcional):", "https://...", False, "url"),
        ],
    },
}


def _toggle_password_entry(entry_widget, button_widget, revealed):
    """Toggle a readonly masked entry while preserving its readonly state."""
    next_revealed = not revealed
    was_readonly = entry_widget.cget("state") == "readonly"
    if was_readonly:
        entry_widget.configure(state="normal")
    try:
        entry_widget.configure(show="" if next_revealed else "*")
    finally:
        if was_readonly:
            entry_widget.configure(state="readonly")
    button_widget.configure(text="🔒" if next_revealed else "👁️")
    return next_revealed


class VaultTab:
    def __init__(
        self, notebook, status_bar, keepass_manager=None, clipboard_manager=None
    ):
        """Inicializa a aba do cofre"""
        self.notebook = notebook
        self.status_bar = status_bar
        self.keepass_manager = (
            keepass_manager if keepass_manager is not None else KeePassManager()
        )
        self.clipboard_manager = clipboard_manager or ClipboardManager(
            notebook.winfo_toplevel(), ConfigManager.get_instance()
        )
        self.current_entries = []
        self.tm = ThemeManager.get_instance()
        self.config_mgr = ConfigManager.get_instance()

    def create(self):
        """Cria a aba do cofre"""
        self.tab_frame = ttkb.Frame(self.notebook)
        self.notebook.add(self.tab_frame, text="🗂️ Cofre KeePass")

        self.main_container = ttkb.Frame(self.tab_frame)
        self.main_container.pack(fill="both", expand=True, padx=15, pady=12)

        self.create_toolbar()
        self.create_vault_list()
        self.create_context_menu()
        self.notebook.bind(
            "<<NotebookTabChanged>>", self._on_notebook_tab_changed, add="+"
        )

        # Carregar dados iniciais SEM autenticação automática
        self.refresh_vault_list()

    def create_toolbar(self):
        """Cria a barra de ferramentas"""
        self.toolbar = ttkb.Frame(self.main_container)
        self.toolbar.pack(fill="x", pady=(0, 10))

        # Lado esquerdo - Busca
        search_frame = ttkb.Frame(self.toolbar)
        search_frame.pack(side="left", fill="x", expand=True)

        ttkb.Label(
            search_frame, text="🔍 Buscar:", font=("Segoe UI", 10, "bold")
        ).pack(side="left")

        self.search_entry = ttkb.Entry(search_frame, font=("Segoe UI", 10), width=28)
        self.search_entry.pack(side="left", padx=(8, 0), fill="x", expand=True)
        self.search_entry.bind("<Return>", lambda e: self.search_vault())
        self.search_entry.bind("<KeyRelease>", self.on_search_change)

        search_btn = ttkb.Button(
            search_frame,
            text="Buscar",
            command=self.search_vault,
            bootstyle="primary-outline",
            width=8,
        )
        search_btn.pack(side="left", padx=(8, 0))

        clear_btn = ttkb.Button(
            search_frame,
            text="✕",
            command=self.clear_search,
            bootstyle="secondary-outline",
            width=3,
        )
        clear_btn.pack(side="left", padx=(4, 0))

        # Lado direito - Ações
        action_frame = ttkb.Frame(self.toolbar)
        action_frame.pack(side="right")

        add_btn = ttkb.Button(
            action_frame,
            text="➕ Nova Entrada",
            command=self.add_entry,
            bootstyle="success",
            width=15,
        )
        add_btn.pack(side="left", padx=(0, 6))

        refresh_btn = ttkb.Button(
            action_frame,
            text="🔄 Atualizar",
            command=lambda: self.refresh_vault_list(unlock_if_locked=True),
            bootstyle="info-outline",
            width=11,
        )
        refresh_btn.pack(side="left", padx=(0, 6))

        backup_btn = ttkb.Button(
            action_frame,
            text="📦 Backup",
            command=self.backup_vault,
            bootstyle="warning-outline",
            width=10,
        )
        backup_btn.pack(side="left", padx=(0, 6))

        import_csv_btn = ttkb.Button(
            action_frame,
            text="📥 Importar CSV",
            command=self.import_csv_entries,
            bootstyle="secondary-outline",
            width=14,
        )
        import_csv_btn.pack(side="left")

    def create_vault_list(self):
        """Cria a lista de visualização do cofre em Treeview"""
        list_frame = ttkb.Frame(self.main_container)
        list_frame.pack(fill="both", expand=True)

        columns = ("type", "title", "username", "url", "modified")
        self.vault_tree = ttk.Treeview(
            list_frame, columns=columns, show="headings", height=14
        )

        headers = {
            "type": "Tipo",
            "title": "Título / Serviço",
            "username": "Usuário / Titular",
            "url": "Website / Link",
            "modified": "Modificado em",
        }

        col_widths = {
            "type": 130,
            "title": 260,
            "username": 180,
            "url": 220,
            "modified": 150,
        }

        for col, header in headers.items():
            self.vault_tree.heading(
                col, text=header, command=lambda c=col: self.sort_by_column(c)
            )
            self.vault_tree.column(col, width=col_widths.get(col, 150), minwidth=80)

        # Scrollbars responsivas
        v_scrollbar = ttk.Scrollbar(
            list_frame, orient="vertical", command=self.vault_tree.yview
        )
        h_scrollbar = ttk.Scrollbar(
            list_frame, orient="horizontal", command=self.vault_tree.xview
        )

        self.vault_tree.configure(
            yscrollcommand=v_scrollbar.set, xscrollcommand=h_scrollbar.set
        )

        # Layout responsivo em grid
        self.vault_tree.grid(row=0, column=0, sticky="nsew")
        v_scrollbar.grid(row=0, column=1, sticky="ns")
        h_scrollbar.grid(row=1, column=0, sticky="ew")

        list_frame.grid_rowconfigure(0, weight=1)
        list_frame.grid_columnconfigure(0, weight=1)

        # Eventos
        self.vault_tree.bind("<Double-1>", self.view_entry_details)
        self.vault_tree.bind("<Button-3>", self.show_context_menu)

    def create_context_menu(self):
        """Cria o menu de contexto com opções completas"""
        self.context_menu = tk.Menu(self.tab_frame, tearoff=0)
        self.context_menu.add_command(
            label="👁️ Ver Detalhes", command=self.view_entry_details
        )
        self.context_menu.add_command(
            label="🌐 Abrir URL no Navegador", command=self.open_selected_url
        )
        self.context_menu.add_separator()
        self.context_menu.add_command(
            label="📋 Copiar Senha", command=self.copy_password
        )
        self.context_menu.add_command(
            label="📋 Copiar Usuário", command=self.copy_username
        )
        self.context_menu.add_command(
            label="📋 Copiar Link/URL", command=self.copy_url
        )
        self.context_menu.add_separator()
        self.context_menu.add_command(label="✏️ Editar", command=self.edit_entry)
        self.context_menu.add_command(label="🗑️ Excluir", command=self.delete_entry)

    def get_entry_type_info(self, entry: dict) -> tuple:
        """Determina o tipo e ícone do modelo de entrada"""
        props = entry.get("custom_properties", {})
        saved_type = props.get("entry_type")
        if saved_type and saved_type in ENTRY_TEMPLATES:
            tpl = ENTRY_TEMPLATES[saved_type]
            return saved_type, f"{tpl['icon']} {tpl['name'].split()[1]}"

        # Inferir de forma inteligente
        title_lower = entry["title"].lower()
        if any(w in title_lower for w in ["cpf", "rg", "cnh", "cnpj", "passaporte"]):
            return "document", "🪪 Documento"
        elif any(w in title_lower for w in ["cartao", "cartão", "banco", "pix", "itau", "nubank", "bradesco"]):
            return "finance", "💳 Finanças"
        elif any(w in title_lower for w in ["licença", "licenca", "api", "token", "chave"]):
            return "license", "🔑 Licença"
        elif not entry.get("username") and not entry.get("url"):
            return "secure_note", "📝 Nota"
        return "login", "🌐 Login"

    def refresh_vault_list(self, unlock_if_locked=False):
        """Atualiza a lista do cofre na árvore"""
        try:
            for item in self.vault_tree.get_children():
                self.vault_tree.delete(item)

            if self.keepass_manager.is_database_locked():
                self.current_entries = []
                if not unlock_if_locked or not self.keepass_manager.open_database():
                    self.status_bar.update_entries_count("Cofre trancado")
                    self.status_bar.update_status(
                        "Cofre trancado. Use Destrancar / Atualizar para autenticar."
                    )
                    return

            self.current_entries = self.keepass_manager.get_all_entries()

            for entry in self.current_entries:
                _, type_display = self.get_entry_type_info(entry)
                modified_str = (
                    entry["modified"][:16].replace("T", " ")
                    if entry["modified"]
                    else "N/A"
                )

                self.vault_tree.insert(
                    "",
                    "end",
                    values=(
                        type_display,
                        entry["title"],
                        entry["username"] or "—",
                        entry["url"] or "—",
                        modified_str,
                    ),
                )

            count = len(self.current_entries)
            self.status_bar.update_entries_count(f"{count} entradas")

        except Exception as e:
            self.status_bar.update_status(f"Erro ao carregar cofre: {e}")

    def on_search_change(self, event=None):
        """Filtro dinâmico na tabela conforme digitação"""
        query = self.search_entry.get().strip()
        if len(query) >= 2:
            self.filter_entries(query)
        elif len(query) == 0:
            self.refresh_vault_list()

    def clear_search(self):
        """Limpa o campo de busca e restaura a lista"""
        self.search_entry.delete(0, "end")
        self.refresh_vault_list()

    def _on_notebook_tab_changed(self, event=None):
        if self.config_mgr.get("clear_search_on_close", True):
            self.clear_search()

    def filter_entries(self, query):
        """Filtra entradas sem necessidade de autenticação"""
        try:
            for item in self.vault_tree.get_children():
                self.vault_tree.delete(item)

            query_lower = query.lower()
            filtered = []

            for entry in self.current_entries:
                custom_match = any(
                    query_lower in str(v).lower()
                    for v in entry.get("custom_properties", {}).values()
                )
                if (
                    query_lower in entry["title"].lower()
                    or query_lower in (entry["username"] or "").lower()
                    or query_lower in (entry["url"] or "").lower()
                    or query_lower in (entry["notes"] or "").lower()
                    or custom_match
                ):
                    filtered.append(entry)

            for entry in filtered:
                _, type_display = self.get_entry_type_info(entry)
                modified_str = (
                    entry["modified"][:16].replace("T", " ")
                    if entry["modified"]
                    else "N/A"
                )
                self.vault_tree.insert(
                    "",
                    "end",
                    values=(
                        type_display,
                        entry["title"],
                        entry["username"] or "—",
                        entry["url"] or "—",
                        modified_str,
                    ),
                )
        except Exception as e:
            print(f"Erro ao filtrar entradas: {e}")

    def search_vault(self):
        """Busca profunda no cofre"""
        query = self.search_entry.get().strip()
        if not query:
            self.refresh_vault_list()
            return

        try:
            if not verificar_apenas_2fa(self.tab_frame):
                messagebox.showinfo("Cancelado", "Busca cancelada.", parent=self.tab_frame)
                return

            results = self.keepass_manager.search_entries(query)
            if results:
                self.show_search_results(query, results)
            else:
                show_info(
                    "Busca", f"Nenhuma entrada encontrada para '{query}'.", parent=self.tab_frame
                )
        except Exception as e:
            messagebox.showerror("Erro", f"Erro na busca: {e}", parent=self.tab_frame)

    def show_search_results(self, query, results):
        """Janela com resultados de busca detalhados e responsivos"""
        win = ttkb.Toplevel(self.tab_frame)
        win.title(f"Resultados da Busca: '{query}'")
        win.minsize(550, 400)
        center_window(win, 700, 500, parent=self.tab_frame)
        win.transient(self.tab_frame.winfo_toplevel())
        win.grab_set()

        main_frame = ttkb.Frame(win, padding=15)
        main_frame.pack(fill="both", expand=True)

        ttkb.Label(
            main_frame,
            text=f"🔍 {len(results)} entrada(s) encontrada(s) para: '{query}'",
            font=("Segoe UI", 12, "bold"),
            bootstyle="primary",
        ).pack(anchor="w", pady=(0, 10))

        # Tabela de resultados
        cols = ("type", "title", "username", "url")
        tree = ttk.Treeview(main_frame, columns=cols, show="headings", height=10)
        tree.heading("type", text="Tipo")
        tree.heading("title", text="Título")
        tree.heading("username", text="Usuário")
        tree.heading("url", text="Website / URL")

        tree.column("type", width=110)
        tree.column("title", width=200)
        tree.column("username", width=150)
        tree.column("url", width=180)

        for res in results:
            _, t_disp = self.get_entry_type_info(res)
            tree.insert("", "end", values=(t_disp, res["title"], res["username"] or "—", res["url"] or "—"))

        tree.pack(fill="both", expand=True, pady=(0, 10))

        # Botões
        btn_bar = ttkb.Frame(main_frame)
        btn_bar.pack(fill="x")

        def view_sel():
            sel = tree.selection()
            if sel:
                item = tree.item(sel[0])
                title_val = item["values"][1]
                for r in results:
                    if r["title"] == title_val:
                        self.show_entry_details(r)
                        break

        ttkb.Button(
            btn_bar, text="👁️ Ver Detalhes", command=view_sel, bootstyle="primary", width=15
        ).pack(side="left")

        ttkb.Button(
            btn_bar, text="Fechar", command=win.destroy, bootstyle="secondary", width=10
        ).pack(side="right")

    def get_selected_entry(self):
        """Retorna o dicionário da entrada atualmente selecionada"""
        selection = self.vault_tree.selection()
        if not selection:
            return None

        item = self.vault_tree.item(selection[0])
        title = item["values"][1]

        for entry in self.current_entries:
            if entry["title"] == title:
                return entry
        return None

    def show_context_menu(self, event):
        """Exibe o menu de contexto no ponto do clique direito"""
        item = self.vault_tree.identify("item", event.x, event.y)
        if item:
            self.vault_tree.selection_set(item)
            self.context_menu.post(event.x_root, event.y_root)

    def open_selected_url(self):
        """Abre o link da entrada selecionada no navegador"""
        entry = self.get_selected_entry()
        if not entry:
            messagebox.showwarning("Aviso", "Selecione uma entrada!", parent=self.tab_frame)
            return
        url = entry.get("url", "")
        if url and url != "—":
            open_safe_url(url, parent_window=self.tab_frame)
        else:
            messagebox.showinfo("URL", "Esta entrada não possui endereço web cadastrado.", parent=self.tab_frame)

    def copy_url(self):
        """Copia a URL da entrada selecionada"""
        entry = self.get_selected_entry()
        if not entry:
            return
        url = entry.get("url", "")
        if url and url != "—":
            self.clipboard_manager.copy(url)
            update_status(self.status_bar, "Link copiado para a área de transferência.")
        else:
            messagebox.showinfo("URL", "Esta entrada não possui link cadastrado.", parent=self.tab_frame)

    def view_entry_details(self, event=None):
        """Visualiza detalhes completos da entrada com 2FA"""
        entry = self.get_selected_entry()
        if not entry:
            if event is None:
                messagebox.showwarning("Aviso", "Selecione uma entrada!", parent=self.tab_frame)
            return

        try:
            if not verificar_apenas_2fa(self.tab_frame):
                return
            self.show_entry_details(entry)
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao exibir detalhes: {e}", parent=self.tab_frame)

    # =========================================================================
    # DIÁLOGO DE DETALHES DA ENTRADA COM HYPERLINKS E CAMPOS PERSONALIZADOS
    # =========================================================================
    def show_entry_details(self, entry: dict):
        """Exibe janela com detalhes organizados, links clicáveis e dados protegidos"""
        details_win = ttkb.Toplevel(self.tab_frame)
        details_win.title(f"Detalhes: {entry['title']}")
        details_win.minsize(540, 460)
        center_window(details_win, 650, 580, parent=self.tab_frame)
        details_win.transient(self.tab_frame.winfo_toplevel())
        details_win.grab_set()
        details_win.bind(
            "<Destroy>",
            lambda event: self.clear_search()
            if event.widget is details_win
            and self.config_mgr.get("clear_search_on_close", True)
            else None,
            add="+",
        )

        root_container = ttkb.Frame(details_win, padding=15)
        root_container.pack(fill="both", expand=True)

        # Header do card
        header_frame = ttkb.Frame(root_container)
        header_frame.pack(fill="x", pady=(0, 10))

        type_key, type_label = self.get_entry_type_info(entry)
        ttkb.Label(
            header_frame,
            text=f"{type_label} | {entry['title']}",
            font=("Segoe UI", 14, "bold"),
            bootstyle="primary",
        ).pack(side="left")

        # Container rolável para campos e notas
        scroll = ScrollableFrame(root_container)
        scroll.pack(fill="both", expand=True, pady=(0, 10))
        content = scroll.content

        # Seção de Informações Principais
        info_frame = ttkb.LabelFrame(content, text="Dados Principais", padding=12)
        info_frame.pack(fill="x", expand=True, pady=(0, 10))

        # Título
        self._add_detail_row(info_frame, "Título:", entry["title"])

        # Usuário / Identificador
        if entry.get("username"):
            self._add_detail_row(info_frame, "Usuário / Titular:", entry["username"], can_copy=True)

        # URL com Hyperlink Clicável
        url_val = entry.get("url", "").strip()
        if url_val:
            url_row = ttkb.Frame(info_frame)
            url_row.pack(fill="x", pady=3)

            ttkb.Label(
                url_row, text="Website / URL:", font=("Segoe UI", 10, "bold"), width=16
            ).pack(side="left")

            # Link Clicável
            link_lbl = ttkb.Label(
                url_row,
                text=url_val,
                font=("Segoe UI", 10, "underline"),
                bootstyle="primary",
                cursor="hand2",
            )
            link_lbl.pack(side="left", fill="x", expand=True, anchor="w")
            link_lbl.bind("<Button-1>", lambda e, u=url_val: open_safe_url(u, parent_window=details_win))

            # Botão de Abrir Link
            open_btn = ttkb.Button(
                url_row,
                text="🌐 Abrir",
                command=lambda u=url_val: open_safe_url(u, parent_window=details_win),
                bootstyle="primary-outline",
                width=7,
            )
            open_btn.pack(side="right", padx=(5, 0))

            # Botão de Copiar Link
            copy_url_btn = ttkb.Button(
                url_row,
                text="📋 Copiar",
                command=lambda u=url_val: self.copy_to_clipboard(u, "Link copiado!"),
                bootstyle="secondary-outline",
                width=8,
            )
            copy_url_btn.pack(side="right")

        # Senha Principal (com máscara e revelação)
        if entry.get("password"):
            pass_row = ttkb.Frame(info_frame)
            pass_row.pack(fill="x", pady=4)

            ttkb.Label(
                pass_row, text="Senha / Segredo:", font=("Segoe UI", 10, "bold"), width=16
            ).pack(side="left")

            pass_var = tk.StringVar(value=entry["password"])
            mask_by_default = self.config_mgr.get(
                "mask_passwords_by_default", True
            )
            password_is_revealed = not mask_by_default
            pass_entry = ttkb.Entry(
                pass_row,
                textvariable=pass_var,
                font=("Consolas", 11),
                state="readonly",
                show="*" if mask_by_default else "",
            )
            pass_entry.pack(side="left", fill="x", expand=True)

            def toggle_pass():
                nonlocal password_is_revealed
                password_is_revealed = _toggle_password_entry(
                    pass_entry,
                    eye_btn,
                    password_is_revealed,
                )

            eye_btn = ttkb.Button(
                pass_row, text="👁️", width=3, command=toggle_pass, bootstyle="outline-secondary"
            )
            eye_btn.pack(side="left", padx=4)

            copy_pass_btn = ttkb.Button(
                pass_row,
                text="📋 Copiar",
                command=lambda: self.copy_to_clipboard(
                    entry["password"], "Senha copiada!", sensitive=True
                ),
                bootstyle="primary",
                width=8,
            )
            copy_pass_btn.pack(side="left")

        # Datas
        if entry.get("created"):
            created_fmt = entry["created"][:16].replace("T", " ")
            self._add_detail_row(info_frame, "Criado em:", created_fmt)
        if entry.get("modified"):
            mod_fmt = entry["modified"][:16].replace("T", " ")
            self._add_detail_row(info_frame, "Modificado em:", mod_fmt)

        # Seção de Campos Personalizados
        custom_props = entry.get("custom_properties", {})
        protected_props = entry.get("protected_properties", [])

        # Filtrar propriedades internas
        display_props = {
            k: v for k, v in custom_props.items()
            if k not in ("entry_type",) and str(v).strip()
        }

        if display_props:
            custom_frame = ttkb.LabelFrame(
                content, text="Campos e Informações Adicionais", padding=12
            )
            custom_frame.pack(fill="x", expand=True, pady=(0, 10))

            for prop_name, prop_val in display_props.items():
                is_protected = prop_name in protected_props
                prop_row = ttkb.Frame(custom_frame)
                prop_row.pack(fill="x", pady=3)

                label_text = f"{prop_name}:"
                ttkb.Label(
                    prop_row, text=label_text, font=("Segoe UI", 10, "bold"), width=22
                ).pack(side="left")

                if is_protected:
                    # Campo protegido com máscara
                    property_is_revealed = not self.config_mgr.get(
                        "mask_passwords_by_default", True
                    )
                    p_entry = ttkb.Entry(
                        prop_row,
                        font=("Consolas", 10),
                        show="*"
                        if not property_is_revealed
                        else "",
                        width=24,
                    )
                    p_entry.insert(0, prop_val)
                    p_entry.configure(state="readonly")
                    p_entry.pack(side="left", fill="x", expand=True)

                    def make_toggle(entry_widget, btn):
                        revealed = [property_is_revealed]

                        def _t():
                            revealed[0] = _toggle_password_entry(
                                entry_widget,
                                btn,
                                revealed[0],
                            )
                        return _t

                    t_btn = ttkb.Button(
                        prop_row, text="👁️", width=3, bootstyle="outline-secondary"
                    )
                    t_btn.configure(command=make_toggle(p_entry, t_btn))
                    t_btn.pack(side="left", padx=4)

                    ttkb.Button(
                        prop_row,
                        text="📋",
                        width=3,
                        command=lambda v=prop_val: self.copy_to_clipboard(
                            v, f"{prop_name} copiado!", sensitive=True
                        ),
                        bootstyle="secondary-outline",
                    ).pack(side="left")

                else:
                    # Campo normal (se for URL, exibir clicável)
                    is_valid, norm_url, _ = normalize_and_validate_url(prop_val)
                    if is_valid and ("http" in prop_val or ".com" in prop_val or ".br" in prop_val):
                        link = ttkb.Label(
                            prop_row,
                            text=prop_val,
                            font=("Segoe UI", 10, "underline"),
                            bootstyle="primary",
                            cursor="hand2",
                        )
                        link.pack(side="left", fill="x", expand=True, anchor="w")
                        link.bind("<Button-1>", lambda e, u=norm_url: open_safe_url(u, parent_window=details_win))
                    else:
                        ttkb.Label(
                            prop_row, text=prop_val, font=("Segoe UI", 10)
                        ).pack(side="left", fill="x", expand=True, anchor="w")

                    ttkb.Button(
                        prop_row,
                        text="📋",
                        width=3,
                        command=lambda v=prop_val: self.copy_to_clipboard(
                            v, f"{prop_name} copiado!", sensitive=False
                        ),
                        bootstyle="secondary-outline",
                    ).pack(side="right")

        # Notas Seguras
        notes_text = entry.get("notes", "").strip()
        if notes_text:
            notes_frame = ttkb.LabelFrame(content, text="Anotações Seguras", padding=12)
            notes_frame.pack(fill="both", expand=True, pady=(0, 10))

            txt = tk.Text(
                notes_frame,
                height=5,
                font=("Segoe UI", 10),
                wrap="word",
                padx=6,
                pady=6,
            )
            txt.pack(fill="both", expand=True)
            txt.insert("1.0", notes_text)
            txt.configure(state="disabled")

        # Barra de Botões Fixada na Base
        btn_bar = ttkb.Frame(root_container)
        btn_bar.pack(fill="x", pady=(5, 0))

        if entry.get("password"):
            ttkb.Button(
                btn_bar,
                text="📋 Copiar Senha",
                command=lambda: self.copy_to_clipboard(
                    entry["password"], "Senha copiada!", sensitive=True
                ),
                bootstyle="primary",
                width=16,
            ).pack(side="left", padx=(0, 6))

        if entry.get("username"):
            ttkb.Button(
                btn_bar,
                text="📋 Copiar Usuário",
                command=lambda: self.copy_to_clipboard(entry["username"], "Usuário copiado!"),
                bootstyle="info",
                width=16,
            ).pack(side="left", padx=(0, 6))

        ttkb.Button(
            btn_bar,
            text="✏️ Editar",
            command=lambda: [details_win.destroy(), self.edit_entry_dialog(entry)],
            bootstyle="warning",
            width=12,
        ).pack(side="left", padx=(0, 6))

        ttkb.Button(
            btn_bar,
            text="Fechar",
            command=details_win.destroy,
            bootstyle="secondary",
            width=10,
        ).pack(side="right")

    def _add_detail_row(self, parent, label_text: str, value_text: str, can_copy=False):
        """Helper para adicionar linha de detalhe padronizada"""
        row = ttkb.Frame(parent)
        row.pack(fill="x", pady=3)

        ttkb.Label(
            row, text=label_text, font=("Segoe UI", 10, "bold"), width=16
        ).pack(side="left")

        ttkb.Label(
            row, text=value_text, font=("Segoe UI", 10)
        ).pack(side="left", fill="x", expand=True, anchor="w")

        if can_copy and value_text:
            ttkb.Button(
                row,
                text="📋",
                width=3,
                command=lambda: self.copy_to_clipboard(value_text, f"{label_text.replace(':', '')} copiado!"),
                bootstyle="secondary-outline",
            ).pack(side="right")

    # =========================================================================
    # EDITOR COMPLETO DE ENTRADA COM MODELOS E CAMPOS PERSONALIZADOS
    # =========================================================================
    def add_entry(self):
        """Adiciona nova entrada COM 2FA"""
        try:
            if not verificar_apenas_2fa(self.tab_frame):
                return
            self.show_entry_editor()
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao adicionar entrada: {e}", parent=self.tab_frame)

    def edit_entry(self):
        """Edita entrada selecionada COM 2FA"""
        entry = self.get_selected_entry()
        if not entry:
            messagebox.showwarning("Aviso", "Selecione uma entrada!", parent=self.tab_frame)
            return

        try:
            if not verificar_apenas_2fa(self.tab_frame):
                return
            self.edit_entry_dialog(entry)
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao editar entrada: {e}", parent=self.tab_frame)

    def edit_entry_dialog(self, entry):
        """Abre o editor para entrada existente"""
        self.show_entry_editor(entry)

    def show_entry_editor(self, entry=None):
        """
        Diálogo dinâmico para Criação e Edição de Entradas.
        Suporta Modelos Estruturados, Campos Personalizados Dinâmicos e Proteção KeePass.
        """
        is_edit = entry is not None
        win_title = "Editar Entrada no Cofre" if is_edit else "Nova Entrada no Cofre"

        editor_win = ttkb.Toplevel(self.tab_frame)
        editor_win.title(win_title)
        editor_win.minsize(580, 500)
        center_window(editor_win, 680, 650, parent=self.tab_frame)
        editor_win.transient(self.tab_frame.winfo_toplevel())
        editor_win.grab_set()

        main_box = ttkb.Frame(editor_win, padding=16)
        main_box.pack(fill="both", expand=True)

        # Cabeçalho
        top_header = ttkb.Frame(main_box)
        top_header.pack(fill="x", pady=(0, 10))

        ttkb.Label(
            top_header,
            text=f"{'✏️' if is_edit else '➕'} {win_title}",
            font=("Segoe UI", 14, "bold"),
            bootstyle="primary",
        ).pack(side="left")

        # Modelo selecionado
        current_type_key, _ = self.get_entry_type_info(entry) if is_edit else ("login", "Login")
        selected_type_var = tk.StringVar(value=current_type_key)

        # Container de rolagem responsiva
        scroll = ScrollableFrame(main_box)
        scroll.pack(fill="both", expand=True, pady=(0, 10))
        scroll_content = scroll.content

        # 1. Seletor de Modelo de Entrada
        model_frame = ttkb.LabelFrame(scroll_content, text="Modelo de Entrada", padding=10)
        model_frame.pack(fill="x", expand=True, pady=(0, 12))

        model_row = ttkb.Frame(model_frame)
        model_row.pack(fill="x")

        ttkb.Label(
            model_row, text="Categoria / Tipo:", font=("Segoe UI", 10, "bold"), width=18
        ).pack(side="left")

        type_options = list(ENTRY_TEMPLATES.keys())
        type_names = [ENTRY_TEMPLATES[k]["name"] for k in type_options]

        type_combo = ttkb.Combobox(
            model_row,
            values=type_names,
            state="readonly",
            width=32,
        )
        type_combo.set(ENTRY_TEMPLATES[current_type_key]["name"])
        type_combo.pack(side="left", padx=(0, 10))

        desc_label = ttkb.Label(
            model_frame,
            text=ENTRY_TEMPLATES[current_type_key]["description"],
            font=("Segoe UI", 9, "italic"),
            bootstyle="secondary",
        )
        desc_label.pack(anchor="w", pady=(6, 0))

        # 2. Dados Fundamentais
        basic_frame = ttkb.LabelFrame(scroll_content, text="Dados da Entrada", padding=12)
        basic_frame.pack(fill="x", expand=True, pady=(0, 12))

        # Título (obrigatório)
        ttkb.Label(
            basic_frame, text="Título / Identificador *:", font=("Segoe UI", 10, "bold")
        ).pack(anchor="w")

        title_var = tk.StringVar(value=entry["title"] if is_edit else "")
        title_entry = ttkb.Entry(basic_frame, textvariable=title_var, font=("Segoe UI", 10))
        title_entry.pack(fill="x", pady=(3, 10))

        # Frame de campos recomendados pelo modelo (dinâmico)
        template_fields_frame = ttkb.Frame(basic_frame)
        template_fields_frame.pack(fill="x")

        # Variáveis dos campos centrais
        username_var = tk.StringVar(value=entry["username"] if is_edit else "")
        password_var = tk.StringVar(value=entry["password"] if is_edit else "")
        url_var = tk.StringVar(value=entry["url"] if is_edit else "")

        # Dicionário de variáveis dinâmicas de campos do modelo
        template_field_vars = {}

        # 3. Campos Personalizados Dinâmicos
        custom_frame = ttkb.LabelFrame(scroll_content, text="Campos Personalizados", padding=12)
        custom_frame.pack(fill="x", expand=True, pady=(0, 12))

        custom_rows_container = ttkb.Frame(custom_frame)
        custom_rows_container.pack(fill="x", expand=True)

        # Lista de dicionários guardando as referências das linhas personalizadas
        # cada item: {"key_var": ..., "val_var": ..., "prot_var": ..., "row_frame": ...}
        custom_field_rows = []

        def add_custom_field_row(initial_key="", initial_val="", initial_prot=False):
            """Adiciona uma nova linha para campo personalizado com remoção e proteção"""
            row = ttkb.Frame(custom_rows_container)
            row.pack(fill="x", pady=4)

            k_var = tk.StringVar(value=initial_key)
            v_var = tk.StringVar(value=initial_val)
            p_var = tk.BooleanVar(value=initial_prot)

            # Nome do campo
            k_entry = ttkb.Entry(row, textvariable=k_var, font=("Segoe UI", 9), width=18)
            k_entry.pack(side="left", padx=(0, 6))

            # Valor do campo
            v_entry = ttkb.Entry(
                row,
                textvariable=v_var,
                font=("Segoe UI", 9),
                show="*" if initial_prot else "",
            )
            v_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))

            # Alternar visibilidade
            def toggle_v():
                if v_entry.cget("show") == "":
                    v_entry.configure(show="*")
                    eye.configure(text="👁️")
                else:
                    v_entry.configure(show="")
                    eye.configure(text="🔒")

            eye = ttkb.Button(row, text="👁️", width=3, command=toggle_v, bootstyle="outline-secondary")
            eye.pack(side="left", padx=(0, 6))

            # Checkbox Protegido (criptografado pelo KeePass)
            prot_chk = ttkb.Checkbutton(
                row,
                text="Sensível",
                variable=p_var,
                bootstyle="primary",
            )
            prot_chk.pack(side="left", padx=(0, 6))

            row_info = {
                "key_var": k_var,
                "val_var": v_var,
                "prot_var": p_var,
                "row_frame": row,
            }
            custom_field_rows.append(row_info)

            # Botão de remover linha
            def remove_row():
                row.destroy()
                if row_info in custom_field_rows:
                    custom_field_rows.remove(row_info)

            del_btn = ttkb.Button(
                row, text="✕", width=3, command=remove_row, bootstyle="danger-outline"
            )
            del_btn.pack(side="left")

        # Botão para adicionar novo campo personalizado
        add_prop_btn = ttkb.Button(
            custom_frame,
            text="➕ Adicionar Campo Personalizado",
            command=lambda: add_custom_field_row(),
            bootstyle="primary-outline",
            width=28,
        )
        add_prop_btn.pack(anchor="w", pady=(8, 0))

        # Reconstruir campos recomendados quando o modelo mudar
        def render_template_fields(type_k):
            # Limpar campos anteriores do template
            for w in template_fields_frame.winfo_children():
                w.destroy()

            tpl = ENTRY_TEMPLATES[type_k]
            desc_label.configure(text=tpl["description"])

            for f_key, f_label, f_hint, is_sensitive, role in tpl["fields"]:
                field_box = ttkb.Frame(template_fields_frame)
                field_box.pack(fill="x", pady=4)

                ttkb.Label(
                    field_box, text=f_label, font=("Segoe UI", 10, "bold")
                ).pack(anchor="w")

                if role == "username":
                    e = ttkb.Entry(field_box, textvariable=username_var, font=("Segoe UI", 10))
                    e.pack(fill="x", pady=(2, 0))
                elif role == "password":
                    p_box = ttkb.Frame(field_box)
                    p_box.pack(fill="x", pady=(2, 0))

                    p_entry = ttkb.Entry(
                        p_box,
                        textvariable=password_var,
                        font=("Consolas", 10),
                        show="*",
                    )
                    p_entry.pack(side="left", fill="x", expand=True)

                    def toggle_p(pe=p_entry, b=None):
                        if pe.cget("show") == "":
                            pe.configure(show="*")
                            btn.configure(text="👁️")
                        else:
                            pe.configure(show="")
                            btn.configure(text="🔒")

                    btn = ttkb.Button(
                        p_box, text="👁️", width=3, bootstyle="outline-secondary"
                    )
                    btn.configure(command=lambda pe=p_entry, b=btn: toggle_p(pe, b))
                    btn.pack(side="right", padx=(5, 0))

                elif role == "url":
                    u_box = ttkb.Frame(field_box)
                    u_box.pack(fill="x", pady=(2, 0))

                    u_entry = ttkb.Entry(
                        u_box, textvariable=url_var, font=("Segoe UI", 10)
                    )
                    u_entry.pack(side="left", fill="x", expand=True)

                    # Botão para testar o hyperlink
                    test_btn = ttkb.Button(
                        u_box,
                        text="🌐 Abrir",
                        command=lambda: open_safe_url(url_var.get(), parent_window=editor_win),
                        bootstyle="primary-outline",
                        width=8,
                    )
                    test_btn.pack(side="right", padx=(6, 0))

                else:
                    # Campo específico do modelo que será salvo nas custom_properties
                    var = template_field_vars.get(f_key)
                    if not var:
                        # Obter valor existente se estiver em modo de edição
                        existing_val = ""
                        if is_edit:
                            existing_val = entry.get("custom_properties", {}).get(f_key, "")
                        var = tk.StringVar(value=existing_val)
                        template_field_vars[f_key] = var

                    c_entry = ttkb.Entry(
                        field_box,
                        textvariable=var,
                        font=("Segoe UI", 10),
                        show="*" if is_sensitive else "",
                    )
                    c_entry.pack(fill="x", pady=(2, 0))

        def on_template_selected(event=None):
            name_sel = type_combo.get()
            for k, tpl in ENTRY_TEMPLATES.items():
                if tpl["name"] == name_sel:
                    selected_type_var.set(k)
                    render_template_fields(k)
                    break

        type_combo.bind("<<ComboboxSelected>>", on_template_selected)

        # Renderizar campos iniciais do modelo
        render_template_fields(current_type_key)

        # Se for edição, carregar campos personalizados adicionais existentes
        if is_edit:
            existing_custom = entry.get("custom_properties", {})
            existing_prot = entry.get("protected_properties", [])
            # Chaves que pertencem aos campos do modelo ativo
            model_keys = [f[0] for f in ENTRY_TEMPLATES[current_type_key]["fields"]]

            for k, v in existing_custom.items():
                if k not in model_keys and k != "entry_type":
                    add_custom_field_row(
                        initial_key=k,
                        initial_val=v,
                        initial_prot=(k in existing_prot),
                    )

        # 4. Notas Seguras
        notes_frame = ttkb.LabelFrame(scroll_content, text="Anotações Seguras", padding=12)
        notes_frame.pack(fill="both", expand=True)

        notes_txt = tk.Text(notes_frame, height=5, font=("Segoe UI", 10), wrap="word")
        notes_txt.pack(fill="both", expand=True)
        if is_edit and entry.get("notes"):
            notes_txt.insert("1.0", entry["notes"])

        # Barra de Botões Fixada na Base
        action_bar = ttkb.Frame(main_box)
        action_bar.pack(fill="x", pady=(10, 0))

        def save_entry_action():
            title_val = title_var.get().strip()
            if not title_val:
                messagebox.showerror(
                    "Campo Obrigatório", "O Título da entrada é obrigatório!", parent=editor_win
                )
                title_entry.focus()
                return

            chosen_type = selected_type_var.get()

            # Coletar propriedades personalizadas e protegidas
            custom_props_to_save = {"entry_type": chosen_type}
            protected_props_to_save = []

            # 1. Campos específicos do modelo
            for f_key, f_label, f_hint, is_sensitive, role in ENTRY_TEMPLATES[chosen_type]["fields"]:
                if role == "custom" and f_key in template_field_vars:
                    val = template_field_vars[f_key].get().strip()
                    if val:
                        custom_props_to_save[f_key] = val
                        if is_sensitive:
                            protected_props_to_save.append(f_key)

            # 2. Campos personalizados dinâmicos adicionados pelo usuário
            for row in custom_field_rows:
                k = row["key_var"].get().strip()
                v = row["val_var"].get().strip()
                p = row["prot_var"].get()
                if k and v:
                    custom_props_to_save[k] = v
                    if p:
                        protected_props_to_save.append(k)

            notes_val = notes_txt.get("1.0", "end-1c").strip()

            try:
                if is_edit:
                    success = self.keepass_manager.update_entry(
                        entry["entry_object"],
                        title=title_val,
                        username=username_var.get().strip(),
                        password=password_var.get().strip(),
                        url=url_var.get().strip(),
                        notes=notes_val,
                        custom_properties=custom_props_to_save,
                        protected_properties=protected_props_to_save,
                    )
                else:
                    success = self.keepass_manager.add_entry(
                        title=title_val,
                        username=username_var.get().strip(),
                        password=password_var.get().strip(),
                        url=url_var.get().strip(),
                        notes=notes_val,
                        custom_properties=custom_props_to_save,
                        protected_properties=protected_props_to_save,
                    )

                if success:
                    editor_win.destroy()
                    self.refresh_vault_list()
                    action = "atualizada" if is_edit else "adicionada"
                    update_status(
                        self.status_bar,
                        f"Entrada '{title_val}' {action} com sucesso.",
                    )
                    show_info(
                        "Sucesso",
                        f"Entrada '{title_val}' foi {action} com sucesso no cofre!",
                        parent=self.tab_frame,
                        sound_event="entry_saved" if not is_edit else "notification",
                    )
                else:
                    messagebox.showerror(
                        "Erro", "Falha ao gravar no banco KeePass.", parent=editor_win
                    )

            except Exception as e:
                messagebox.showerror(
                    "Erro ao Salvar", f"Erro durante a gravação:\n{e}", parent=editor_win
                )

        save_btn = ttkb.Button(
            action_bar,
            text="💾 Salvar Entrada",
            command=save_entry_action,
            bootstyle="success",
            width=16,
        )
        save_btn.pack(side="left", padx=(0, 10))

        cancel_btn = ttkb.Button(
            action_bar,
            text="Cancelar",
            command=editor_win.destroy,
            bootstyle="secondary",
            width=12,
        )
        cancel_btn.pack(side="right")

        title_entry.focus()

    # =========================================================================
    # EXCLUSÃO, BACKUP E EXPORTAÇÃO
    # =========================================================================
    def delete_entry(self):
        """Exclui entrada selecionada COM 2FA"""
        entry = self.get_selected_entry()
        if not entry:
            messagebox.showwarning("Aviso", "Selecione uma entrada para excluir!", parent=self.tab_frame)
            return

        if not messagebox.askyesno(
            "Confirmar Exclusão",
            f"Deseja realmente excluir a entrada permanentemente:\n\n'{entry['title']}'?\n\nEsta operação não pode ser desfeita.",
            parent=self.tab_frame,
        ):
            return

        try:
            if not verificar_apenas_2fa(self.tab_frame):
                return

            if self.keepass_manager.delete_entry(entry["entry_object"]):
                self.refresh_vault_list()
                update_status(
                    self.status_bar, f"Entrada '{entry['title']}' excluída."
                )
                show_info("Sucesso", "Entrada excluída com sucesso!", parent=self.tab_frame)
            else:
                messagebox.showerror("Erro", "Falha ao excluir entrada no KeePass.", parent=self.tab_frame)
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao excluir entrada:\n{e}", parent=self.tab_frame)

    def backup_vault(self):
        """Cria cópia de segurança do cofre com 2FA"""
        try:
            if not verificar_apenas_2fa(self.tab_frame):
                return

            backup_path = filedialog.asksaveasfilename(
                title="Salvar Backup do Cofre KeePass",
                defaultextension=".kdbx",
                filetypes=[("Banco KeePass", "*.kdbx"), ("Todos os arquivos", "*.*")],
                parent=self.tab_frame,
            )
            if not backup_path:
                return

            if self.keepass_manager.backup_database(backup_path):
                update_status(self.status_bar, "Backup do cofre realizado.")
                show_info(
                    "Backup",
                    f"Backup salvo com sucesso em:\n{backup_path}",
                    parent=self.tab_frame,
                    sound_event="backup_completed",
                )
            else:
                messagebox.showerror("Erro", "Falha ao criar arquivo de backup.", parent=self.tab_frame)
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao realizar backup:\n{e}", parent=self.tab_frame)

    def import_csv_entries(self):
        """Importa entradas de arquivo CSV com 2FA"""
        try:
            if not verificar_apenas_2fa(self.tab_frame):
                return

            csv_path = filedialog.askopenfilename(
                title="Importar Entradas de Arquivo CSV",
                filetypes=[("Arquivo CSV", "*.csv"), ("Todos os arquivos", "*.*")],
                parent=self.tab_frame,
            )
            if not csv_path:
                return

            if messagebox.askyesno(
                "Confirmar Importação",
                "Deseja importar as entradas do arquivo CSV?\n\nFormato esperado:\ntitle,username,password,url,notes",
                parent=self.tab_frame,
            ):
                if self.keepass_manager.import_from_csv(csv_path):
                    self.refresh_vault_list()
                    update_status(self.status_bar, "Entradas importadas com sucesso.")
                    show_info("Importação", "Entradas importadas com sucesso!", parent=self.tab_frame)
                else:
                    messagebox.showerror("Erro", "Falha ao importar arquivo CSV.", parent=self.tab_frame)
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao importar CSV:\n{e}", parent=self.tab_frame)

    def copy_password(self):
        """Copia senha com 2FA"""
        entry = self.get_selected_entry()
        if not entry:
            messagebox.showwarning("Aviso", "Selecione uma entrada!", parent=self.tab_frame)
            return

        try:
            if not verificar_apenas_2fa(self.tab_frame):
                return
            self.copy_to_clipboard(
                entry["password"], "Senha copiada com segurança!", sensitive=True
            )
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao copiar senha:\n{e}", parent=self.tab_frame)

    def copy_username(self):
        """Copia usuário sem necessidade de 2FA"""
        entry = self.get_selected_entry()
        if not entry:
            return
        self.copy_to_clipboard(entry["username"], "Usuário copiado!")

    def copy_to_clipboard(self, text: str, message: str, sensitive: bool = False):
        """Copia texto para a área de transferência com feedback"""
        if text:
            self.clipboard_manager.copy(text, sensitive=sensitive)
            update_status(self.status_bar, message)
        else:
            messagebox.showinfo("Aviso", "Nenhum conteúdo disponível para cópia.", parent=self.tab_frame)

    def sort_by_column(self, column):
        """Ordena a árvore por coluna"""
        items = [
            (self.vault_tree.set(k, column), k)
            for k in self.vault_tree.get_children("")
        ]
        items.sort()
        for index, (val, k) in enumerate(items):
            self.vault_tree.move(k, "", index)
