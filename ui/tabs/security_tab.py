"""
FortiCore Sentinel - Aba de Segurança e Auditoria com Identidade Windows 7 Aero
"""

import tkinter as tk
from tkinter import filedialog
import ttkbootstrap as ttkb
from ttkbootstrap.constants import *
import os
import datetime

from core.keepass_manager import KeePassManager
from ui.theme_manager import ThemeManager, center_window
from ui.components.scrollable_frame import ScrollableFrame
from utils.notifications import messagebox, show_info, update_status


class SecurityTab:
    def __init__(self, notebook, status_bar, vault_tab_ref=None, keepass_manager=None):
        self.notebook = notebook
        self.status_bar = status_bar
        self.vault_tab_ref = vault_tab_ref
        self.keepass_manager = (
            keepass_manager if keepass_manager is not None else KeePassManager()
        )
        self.tm = ThemeManager.get_instance()

    def create(self):
        """Cria a aba de configurações de segurança com container rolável responsivo"""
        self.tab_frame = ttkb.Frame(self.notebook)
        self.notebook.add(self.tab_frame, text="🔒 Segurança")

        scroll = ScrollableFrame(self.tab_frame)
        scroll.pack(fill="both", expand=True, padx=15, pady=12)
        self.main_container = scroll.content

        self.create_security_status()
        self.create_2fa_section()
        self.create_database_management()

    def create_security_status(self):
        """Cria seção de status de segurança"""
        status_frame = ttkb.LabelFrame(
            self.main_container,
            text="🛡️ Status de Proteção Ativa",
            bootstyle="success",
            padding=16,
        )
        status_frame.pack(fill="x", expand=True, pady=(0, 15))

        security_info = """✅ Banco de Dados KeePass (.kdbx v4) — Criptografia de padrão militar
✅ Derivação de Chaves Argon2 KDF com alto custo de memória contra ataques de força bruta
✅ Assinatura e Verificação Estrita de Integridade HMAC-SHA256 (Detecção antiadulteração)
✅ Autenticação em Dois Fatores (2FA / TOTP) ativa e sincronizada
✅ Armazenamento 100% Local com isolamento de credenciais na memória
✅ Proteção individual de campos confidenciais no cofre"""

        info_label = ttkb.Label(
            status_frame,
            text=security_info,
            font=("Segoe UI", 9),
            justify="left",
            bootstyle="success",
        )
        info_label.pack(anchor="w")

        # Estatísticas do banco
        self.stats_frame = ttkb.Frame(status_frame)
        self.stats_frame.pack(fill="x", pady=(12, 0))

        self.update_database_stats()

    def test_2fa(self):
        """Testa o funcionamento do 2FA"""
        try:
            from assets.autenticacao_2fa import verificar_apenas_2fa

            if not self.keepass_manager.ensure_open():
                messagebox.showerror(
                    "Cofre Fechado", "Abra o cofre primeiro!", parent=self.tab_frame
                )
                return

            if verificar_apenas_2fa(self.tab_frame, forcar=True):
                show_info(
                    "2FA Validado",
                    "O código de autenticação 2FA foi validado com sucesso!",
                    parent=self.tab_frame,
                )
            else:
                messagebox.showwarning(
                    "2FA",
                    "A validação do código 2FA foi cancelada ou falhou.",
                    parent=self.tab_frame,
                )

        except Exception as e:
            messagebox.showerror("Erro 2FA", f"Falha ao validar 2FA:\n{e}", parent=self.tab_frame)

    def reset_2fa(self):
        """Reconfigura o 2FA"""
        try:
            if not self.keepass_manager.ensure_open():
                messagebox.showerror(
                    "Cofre Fechado", "Abra o cofre primeiro!", parent=self.tab_frame
                )
                return

            if messagebox.askyesno(
                "Confirmar Reconfiguração",
                "Deseja reconfigurar a chave 2FA?\nVocê precisará escanear um novo QR Code.",
                parent=self.tab_frame,
            ):
                from assets.autenticacao_2fa import resetar_configuracao

                resetar_configuracao()
                show_info(
                    "2FA Resetado",
                    "A chave 2FA foi redefinida com sucesso!\nConfigure novamente na próxima abertura.",
                    parent=self.tab_frame,
                )

        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao reconfigurar 2FA:\n{e}", parent=self.tab_frame)

    def update_database_stats(self):
        """Atualiza as estatísticas do banco de dados"""
        for widget in self.stats_frame.winfo_children():
            widget.destroy()

        db_path = self.keepass_manager.get_database_path()
        if db_path and os.path.exists(db_path):
            if self.keepass_manager.is_database_locked():
                stats_text = "Cofre bloqueado. Destranque-o para consultar as estatísticas."
            else:
                try:
                    stats = self.keepass_manager.get_database_stats()

                    size_kb = stats.get("database_size", 0) / 1024
                    num_entries = stats.get("total_entries", 0)
                    integrity_ok = stats.get("integrity_verified", False)

                    if stats.get("last_modified"):
                        last_modified = datetime.datetime.fromisoformat(
                            stats["last_modified"]
                        ).strftime("%d/%m/%Y %H:%M:%S")
                    else:
                        last_modified = "Desconhecido"

                    stats_text = (
                        f"📁 Arquivo: {os.path.basename(db_path)}  |  "
                        f"🔢 Entradas: {num_entries}  |  "
                        f"💾 Tamanho: {size_kb:.1f} KB  |  "
                        f"🕒 Modificação: {last_modified}  |  "
                        f"🛡️ HMAC: {'✅ Válido' if integrity_ok else '❌ Inconsistente'}"
                    )
                except Exception as e:
                    stats_text = f"Erro ao obter estatísticas do banco: {e}"
        else:
            stats_text = "❌ Nenhum arquivo de cofre localizado."

        stats_label = ttkb.Label(
            self.stats_frame,
            text=stats_text,
            font=("Segoe UI", 9),
            bootstyle="info",
        )
        stats_label.pack(anchor="w")

    def create_2fa_section(self):
        """Cria seção de configurações 2FA"""
        twofa_frame = ttkb.LabelFrame(
            self.main_container,
            text="🔐 Autenticação em Dois Fatores (2FA / TOTP)",
            bootstyle="primary",
            padding=16,
        )
        twofa_frame.pack(fill="x", expand=True, pady=(0, 15))

        desc_label = ttkb.Label(
            twofa_frame,
            text="A autenticação em 2 fatores é obrigatória para operações de acesso, edição e exportação do cofre.\nUse o Google Authenticator ou outro aplicativo compatível para gerar os códigos temporários.",
            font=("Segoe UI", 9),
            justify="left",
        )
        desc_label.pack(anchor="w", pady=(0, 12))

        twofa_buttons = ttkb.Frame(twofa_frame)
        twofa_buttons.pack(fill="x")

        test_2fa_btn = ttkb.Button(
            twofa_buttons,
            text="🧪 Testar Código 2FA",
            command=self.test_2fa,
            bootstyle="primary-outline",
            width=20,
        )
        test_2fa_btn.pack(side="left", padx=(0, 10))

        reset_2fa_btn = ttkb.Button(
            twofa_buttons,
            text="🔄 Reconfigurar 2FA",
            command=self.reset_2fa,
            bootstyle="warning-outline",
            width=20,
        )
        reset_2fa_btn.pack(side="left")

    def create_database_management(self):
        """Cria seção de gerenciamento e integridade do banco"""
        db_frame = ttkb.LabelFrame(
            self.main_container,
            text="🗄️ Gerenciamento e Integridade do Cofre",
            bootstyle="info",
            padding=16,
        )
        db_frame.pack(fill="x", expand=True, pady=(0, 15))

        # Primeira linha - Operações de integridade
        ops_row1 = ttkb.Frame(db_frame)
        ops_row1.pack(fill="x", pady=(0, 10))

        verify_btn = ttkb.Button(
            ops_row1,
            text="🔍 Verificar Integridade HMAC",
            command=self.verify_integrity,
            bootstyle="info-outline",
            width=25,
        )
        verify_btn.pack(side="left", padx=(0, 10))

        stats_btn = ttkb.Button(
            ops_row1,
            text="📊 Estatísticas Detalhadas",
            command=self.show_detailed_stats,
            bootstyle="secondary-outline",
            width=22,
        )
        stats_btn.pack(side="left")

        # Segunda linha - Operações avançadas
        ops_row2 = ttkb.Frame(db_frame)
        ops_row2.pack(fill="x")

        change_pass_btn = ttkb.Button(
            ops_row2,
            text="🔑 Alterar Senha Mestra",
            command=self.change_master_password,
            bootstyle="warning-outline",
            width=25,
        )
        change_pass_btn.pack(side="left", padx=(0, 10))

        export_btn = ttkb.Button(
            ops_row2,
            text="📤 Exportar Lista (CSV)",
            command=self.export_entries_list,
            bootstyle="secondary-outline",
            width=22,
        )
        export_btn.pack(side="left")

    def verify_integrity(self):
        """Verifica integridade do banco via HMAC-SHA256"""
        try:
            if self.keepass_manager._verify_database_integrity():
                show_info(
                    "Integridade Verificada",
                    "✅ O banco de dados do cofre está íntegro!\nNenhuma alteração ou adulteração externa detectada.",
                    parent=self.tab_frame,
                )
                update_status(
                    self.status_bar, "Integridade HMAC verificada com sucesso."
                )
            else:
                messagebox.showerror(
                    "Falha de Integridade",
                    "❌ Assinatura HMAC inválida ou arquivo adulterado!",
                    parent=self.tab_frame,
                )
        except Exception as e:
            messagebox.showerror("Erro", f"Erro na verificação de integridade:\n{e}", parent=self.tab_frame)

    def show_detailed_stats(self):
        """Mostra estatísticas detalhadas do banco em diálogo centralizado"""
        try:
            stats = self.keepass_manager.get_database_stats()

            stats_text = f"""📊 Estatísticas Detalhadas do Cofre

🔢 Total de Entradas: {stats.get('total_entries', 0)}
📁 Grupos Organizacionais: {stats.get('total_groups', 0)}
💾 Tamanho do Arquivo: {stats.get('database_size', 0) / 1024:.2f} KB
🛡️ Integridade HMAC: {'✅ Verificada' if stats.get('integrity_verified') else '❌ Inconsistente'}

📅 Criado em: {stats.get('created', 'Desconhecido')}
🕒 Última Modificação: {stats.get('last_modified', 'Desconhecido')}

📂 Local: {self.keepass_manager.get_database_path()}"""

            messagebox.showinfo("Estatísticas do Cofre", stats_text, parent=self.tab_frame)

        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao obter estatísticas:\n{e}", parent=self.tab_frame)

    def change_master_password(self):
        """Altera a senha mestra do cofre com 2FA"""
        try:
            if not self.keepass_manager.ensure_open():
                messagebox.showerror(
                    "Cofre Fechado", "Abra o cofre primeiro!", parent=self.tab_frame
                )
                return

            from assets.autenticacao_2fa import verificar_apenas_2fa

            if not verificar_apenas_2fa(self.tab_frame):
                return

            dialog_result = self._show_password_change_dialog()

            if dialog_result:
                new_password, confirm_password = dialog_result

                if new_password == confirm_password:
                    if self.keepass_manager.change_master_password(new_password):
                        show_info(
                            "Sucesso",
                            "A senha mestra do cofre foi alterada com sucesso!",
                            parent=self.tab_frame,
                        )
                        update_status(self.status_bar, "Senha mestra alterada.")

                        try:
                            from assets.autenticacao_2fa import (
                                salvar_config_cofre,
                                obter_config_cofre,
                                hash_senha,
                            )

                            config = obter_config_cofre()
                            nome_cofre = config.get("nome_cofre", "FortiCore")
                            salvar_config_cofre(nome_cofre, hash_senha(new_password))
                        except Exception as e:
                            print(f"Aviso ao atualizar configuração 2FA: {e}")
                    else:
                        messagebox.showerror(
                            "Erro", "Falha ao alterar senha no arquivo KeePass.", parent=self.tab_frame
                        )
                else:
                    messagebox.showerror(
                        "Senhas Diferentes", "As senhas digitadas não coincidem!", parent=self.tab_frame
                    )

        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao alterar senha:\n{e}", parent=self.tab_frame)

    def _show_password_change_dialog(self):
        """Mostra diálogo personalizado para mudança de senha"""
        dialog = ttkb.Toplevel(self.tab_frame)
        dialog.title("🔑 Alterar Senha Mestra")
        dialog.minsize(380, 260)
        dialog.resizable(False, False)
        center_window(dialog, 420, 280, parent=self.tab_frame)
        dialog.transient(self.tab_frame.winfo_toplevel())
        dialog.grab_set()

        result = None

        main_frame = ttkb.Frame(dialog, padding=20)
        main_frame.pack(fill="both", expand=True)

        ttkb.Label(
            main_frame,
            text="Nova Senha Mestra",
            font=("Segoe UI", 12, "bold"),
            bootstyle="primary",
        ).pack(anchor="w", pady=(0, 15))

        ttkb.Label(
            main_frame,
            text="Nova senha (mínimo 8 caracteres):",
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w", pady=(0, 4))

        new_password_var = tk.StringVar()
        new_password_entry = ttkb.Entry(
            main_frame, textvariable=new_password_var, show="*", font=("Consolas", 10)
        )
        new_password_entry.pack(fill="x", pady=(0, 12))

        ttkb.Label(
            main_frame, text="Confirmar nova senha:", font=("Segoe UI", 9, "bold")
        ).pack(anchor="w", pady=(0, 4))

        confirm_password_var = tk.StringVar()
        confirm_password_entry = ttkb.Entry(
            main_frame,
            textvariable=confirm_password_var,
            show="*",
            font=("Consolas", 10),
        )
        confirm_password_entry.pack(fill="x", pady=(0, 15))

        btn_frame = ttkb.Frame(main_frame)
        btn_frame.pack(fill="x")

        def on_confirm():
            nonlocal result
            new_pass = new_password_var.get()
            confirm_pass = confirm_password_var.get()

            if len(new_pass) < 8:
                messagebox.showerror(
                    "Senha Curta",
                    "A senha deve ter pelo menos 8 caracteres!",
                    parent=dialog,
                )
                return

            if not new_pass or not confirm_pass:
                messagebox.showerror(
                    "Campos Vazios", "Preencha ambos os campos de senha!", parent=dialog
                )
                return

            result = (new_pass, confirm_pass)
            dialog.destroy()

        def on_cancel():
            dialog.destroy()

        ttkb.Button(
            btn_frame, text="Confirmar", command=on_confirm, bootstyle="success", width=12
        ).pack(side="right")

        ttkb.Button(
            btn_frame,
            text="Cancelar",
            command=on_cancel,
            bootstyle="secondary",
            width=10,
        ).pack(side="right", padx=(0, 8))

        new_password_entry.focus()
        dialog.bind("<Return>", lambda e: on_confirm())
        dialog.bind("<Escape>", lambda e: on_cancel())

        dialog.wait_window()
        return result

    def export_entries_list(self):
        """Exporta lista de entradas para CSV com 2FA"""
        try:
            from assets.autenticacao_2fa import verificar_apenas_2fa

            if not verificar_apenas_2fa(self.tab_frame):
                return

            export_path = filedialog.asksaveasfilename(
                title="Exportar Lista de Entradas para CSV",
                defaultextension=".csv",
                filetypes=[("Arquivo CSV", "*.csv"), ("Todos os arquivos", "*.*")],
                parent=self.tab_frame,
            )

            if export_path:
                if self.keepass_manager.export_to_csv(export_path):
                    show_info(
                        "Exportação Concluída",
                        f"Lista exportada com sucesso em:\n{export_path}",
                        parent=self.tab_frame,
                    )
                    update_status(self.status_bar, "Lista exportada para CSV.")
                else:
                    messagebox.showerror("Erro", "Falha na exportação do arquivo CSV.", parent=self.tab_frame)

        except Exception as e:
            messagebox.showerror("Erro", f"Erro na exportação:\n{e}", parent=self.tab_frame)
