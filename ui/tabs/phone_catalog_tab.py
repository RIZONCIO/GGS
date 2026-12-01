"""KeePass-backed, independent phone-contact catalog."""

import csv
import os
import uuid
import tkinter as tk
from tkinter import filedialog

import ttkbootstrap as ttkb

from ui.components.scrollable_frame import ScrollableFrame
from ui.theme_manager import center_window
from utils.contact_import import (
    CONTACT_FIELDS,
    decode_qr_vcard,
    export_vcards,
    parse_csv_contacts,
    parse_vcards,
    phone_key,
)


FIELD_LABELS = {
    "name": "Nome",
    "phone": "Telefone",
    "email": "E-mail",
    "category": "Categoria",
    "address": "Endereço",
    "notes": "Notas",
}


class PhoneCatalogTab:
    def __init__(self, notebook, status_bar, keepass_manager):
        self.notebook = notebook
        self.status_bar = status_bar
        self.keepass_manager = keepass_manager
        self.contacts = []
        self._selected_contact = None

    def create(self):
        self.tab_frame = ttkb.Frame(self.notebook)
        self.notebook.add(self.tab_frame, text="☎ Catálogo Telefônico")
        outer = ttkb.Frame(self.tab_frame, padding=12)
        outer.pack(fill="both", expand=True)

        toolbar = ttkb.Frame(outer)
        toolbar.pack(fill="x", pady=(0, 8))
        ttkb.Button(toolbar, text="Novo contato", command=self.add_contact).pack(
            side="left", padx=(0, 5)
        )
        ttkb.Button(toolbar, text="Editar", command=self.edit_contact).pack(
            side="left", padx=5
        )
        ttkb.Button(toolbar, text="Excluir", command=self.delete_contact).pack(
            side="left", padx=5
        )
        ttkb.Button(toolbar, text="Importar VCF/CSV", command=self.import_contacts).pack(
            side="left", padx=5
        )
        ttkb.Button(toolbar, text="Importar QR de imagem", command=self.import_qr).pack(
            side="left", padx=5
        )
        ttkb.Button(toolbar, text="Exportar VCF", command=self.export_contacts).pack(
            side="left", padx=5
        )
        ttkb.Button(toolbar, text="Exportar CSV", command=self.export_csv).pack(
            side="left", padx=5
        )

        filters = ttkb.Frame(outer)
        filters.pack(fill="x", pady=(0, 8))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.refresh())
        ttkb.Entry(filters, textvariable=self.search_var).pack(
            side="left", fill="x", expand=True, padx=(0, 8)
        )
        self.category_var = tk.StringVar(value="Todas as categorias")
        self.category_filter = ttkb.Combobox(
            filters,
            textvariable=self.category_var,
            state="readonly",
            width=24,
            values=("Todas as categorias",),
        )
        self.category_filter.pack(side="right")
        self.category_filter.bind("<<ComboboxSelected>>", lambda _event: self.refresh())

        tree_frame = ttkb.Frame(outer)
        tree_frame.pack(fill="both", expand=True)
        columns = ("name", "phone", "email", "category")
        self.tree = ttkb.Treeview(tree_frame, columns=columns, show="headings")
        headings = {
            "name": ("Nome", 200),
            "phone": ("Telefone", 150),
            "email": ("E-mail", 220),
            "category": ("Categoria", 140),
        }
        for column, (heading, width) in headings.items():
            self.tree.heading(column, text=heading)
            self.tree.heading(
                column,
                command=lambda key=column: self._sort_by(key),
            )
            self.tree.column(column, width=width, minwidth=80, anchor="w")
        scroll = ttkb.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.tag_configure("duplicate", foreground="#a94442")
        self._sort_reverse = {}
        self.tree.bind("<Double-1>", lambda _event: self.edit_contact())
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.refresh()

    def refresh(self):
        selected = self._selected_contact
        self.tree.delete(*self.tree.get_children())
        if self.keepass_manager.is_database_locked():
            self.contacts = []
            self._selected_contact = None
            self.status_bar.update_status(
                "Desbloqueie o cofre para acessar o Catálogo Telefônico."
            )
            return

        self.contacts = self.keepass_manager.get_contact_entries()
        duplicates = {}
        for contact in self.contacts:
            key = phone_key(contact["phone"])
            if key:
                duplicates[key] = duplicates.get(key, 0) + 1
        categories = sorted(
            {contact["category"] for contact in self.contacts if contact["category"]}
        )
        self.category_filter.configure(
            values=("Todas as categorias", *categories)
        )

        query = self.search_var.get().casefold().strip()
        category = self.category_var.get()
        for index, contact in enumerate(self.contacts):
            searchable = " ".join(contact[field] for field in CONTACT_FIELDS).casefold()
            if query and query not in searchable:
                continue
            if category != "Todas as categorias" and contact["category"] != category:
                continue
            tags = ("duplicate",) if phone_key(contact["phone"]) in duplicates and duplicates[phone_key(contact["phone"])] > 1 else ()
            self.tree.insert(
                "",
                "end",
                iid=str(index),
                values=(
                    contact["name"],
                    contact["phone"],
                    contact["email"],
                    contact["category"],
                ),
                tags=tags,
            )
        if selected is not None:
            for index, contact in enumerate(self.contacts):
                if contact["id"] == selected:
                    item = str(index)
                    if self.tree.exists(item):
                        self.tree.selection_set(item)
                    break

    def _on_select(self, _event=None):
        selection = self.tree.selection()
        if not selection:
            self._selected_contact = None
            return
        try:
            contact = self.contacts[int(selection[0])]
        except (IndexError, ValueError):
            self._selected_contact = None
        else:
            self._selected_contact = contact["id"]

    def _sort_by(self, column):
        reverse = self._sort_reverse.get(column, False)
        rows = [
            (self.tree.set(item, column).casefold(), item)
            for item in self.tree.get_children()
        ]
        for position, (_, item) in enumerate(sorted(rows, reverse=reverse)):
            self.tree.move(item, "", position)
        self._sort_reverse[column] = not reverse

    def _selected_record(self):
        selection = self.tree.selection()
        if not selection:
            return None
        try:
            return self.contacts[int(selection[0])]
        except (IndexError, ValueError):
            return None

    def add_contact(self):
        self._contact_dialog()

    def edit_contact(self):
        contact = self._selected_record()
        if contact:
            self._contact_dialog(contact)

    def _contact_dialog(self, contact=None):
        window = ttkb.Toplevel(self.tab_frame)
        window.title("Editar contato" if contact else "Novo contato")
        window.minsize(460, 440)
        center_window(window, 540, 560, parent=self.tab_frame)
        window.transient(self.tab_frame.winfo_toplevel())
        window.grab_set()

        scroll = ScrollableFrame(window)
        scroll.pack(fill="both", expand=True, padx=14, pady=(14, 4))
        variables = {}
        for field in CONTACT_FIELDS[:-1]:
            row = ttkb.Frame(scroll.content)
            row.pack(fill="x", pady=5)
            ttkb.Label(row, text=FIELD_LABELS[field], width=14).pack(side="left")
            value = tk.StringVar(value=contact[field] if contact else "")
            ttkb.Entry(row, textvariable=value).pack(side="left", fill="x", expand=True)
            variables[field] = value
        ttkb.Label(scroll.content, text=FIELD_LABELS["notes"]).pack(anchor="w", pady=(6, 2))
        notes = tk.Text(scroll.content, height=5, wrap="word")
        notes.pack(fill="x")
        if contact:
            notes.insert("1.0", contact["notes"])

        def save():
            values = {field: var.get().strip() for field, var in variables.items()}
            values["notes"] = notes.get("1.0", "end-1c").strip()
            if not values["name"] and not values["phone"]:
                from tkinter import messagebox

                messagebox.showwarning(
                    "Contato incompleto",
                    "Informe um nome ou telefone.",
                    parent=window,
                )
                return
            identifier = contact["id"] if contact else uuid.uuid4().hex
            properties = {
                "forticore_kind": "contact",
                "contact_id": identifier,
                **values,
            }
            protected = list(CONTACT_FIELDS)
            if contact:
                saved = self.keepass_manager.update_entry(
                    contact["entry"],
                    title="Contato",
                    username="",
                    password="",
                    url="",
                    notes="",
                    custom_properties=properties,
                    protected_properties=protected,
                )
            else:
                saved = self.keepass_manager.add_entry(
                    title="Contato",
                    custom_properties=properties,
                    protected_properties=protected,
                    group_name="FortiCore Contatos",
                )
            if saved:
                window.destroy()
                self.refresh()
                self.status_bar.update_status("Contato salvo no cofre KeePass.")

        actions = ttkb.Frame(window, padding=(14, 6, 14, 14))
        actions.pack(fill="x")
        ttkb.Button(actions, text="Cancelar", command=window.destroy).pack(side="right")
        ttkb.Button(actions, text="Salvar", command=save, bootstyle="primary").pack(
            side="right", padx=(0, 8)
        )

    def delete_contact(self):
        contact = self._selected_record()
        if not contact:
            return
        from tkinter import messagebox

        if messagebox.askyesno(
            "Excluir contato",
            "O contato será removido permanentemente do cofre. Continuar?",
            parent=self.tab_frame,
        ):
            try:
                deleted = self.keepass_manager.delete_contact(contact["entry"])
            except (OSError, ValueError) as error:
                messagebox.showerror(
                    "Falha ao excluir contato", str(error), parent=self.tab_frame
                )
                return
            if not deleted:
                return
            self.refresh()
            self.status_bar.update_status("Contato removido do cofre.")

    def import_contacts(self):
        path = filedialog.askopenfilename(
            parent=self.tab_frame,
            title="Importar contatos",
            filetypes=(("Contatos", "*.vcf *.vcard *.csv"), ("Todos os arquivos", "*.*")),
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8-sig", newline="") as source:
                text = source.read()
            contacts = (
                parse_vcards(text)
                if os.path.splitext(path)[1].lower() in (".vcf", ".vcard")
                else parse_csv_contacts(text)
            )
            imported, duplicates, failed = self._save_imported_contacts(contacts)
        except (OSError, UnicodeError, ValueError, csv.Error) as error:
            from tkinter import messagebox

            messagebox.showerror("Falha na importação", str(error), parent=self.tab_frame)
            return
        self.refresh()
        self.status_bar.update_status(
            f"Importados {imported}; ignorados {duplicates} duplicado(s); "
            f"falhas {failed}."
        )

    def import_qr(self):
        path = filedialog.askopenfilename(
            parent=self.tab_frame,
            title="Selecionar imagem de QR Code autorizado",
            filetypes=(("Imagens", "*.png *.jpg *.jpeg *.bmp *.webp"), ("Todos", "*.*")),
        )
        if not path:
            return
        from tkinter import messagebox

        if not messagebox.askyesno(
            "Importação manual de QR",
            "Confirme que o dispositivo de origem autorizou a exibição deste contato. "
            "O QR contém dados legíveis e não é um canal pareado/criptografado. Importar?",
            parent=self.tab_frame,
        ):
            return
        try:
            contacts = decode_qr_vcard(path)
            imported, duplicates, failed = self._save_imported_contacts(contacts)
        except (OSError, RuntimeError, ValueError, ImportError) as error:
            messagebox.showerror(
                "Falha na importação de QR",
                str(error),
                parent=self.tab_frame,
            )
            return
        self.refresh()
        self.status_bar.update_status(
            f"QR processado: {imported} importado(s), {duplicates} duplicado(s), "
            f"{failed} falha(s)."
        )

    def _save_imported_contacts(self, contacts):
        existing_numbers = {
            phone_key(contact["phone"])
            for contact in self.keepass_manager.get_contact_entries()
            if phone_key(contact["phone"])
        }
        imported = 0
        duplicates = 0
        failed = 0
        for contact in contacts:
            key = phone_key(contact["phone"])
            if key and key in existing_numbers:
                duplicates += 1
                continue
            identifier = uuid.uuid4().hex
            properties = {
                "forticore_kind": "contact",
                "contact_id": identifier,
                **{field: contact.get(field, "") for field in CONTACT_FIELDS},
            }
            if self.keepass_manager.add_entry(
                title="Contato",
                custom_properties=properties,
                protected_properties=list(CONTACT_FIELDS),
                group_name="FortiCore Contatos",
            ):
                imported += 1
                if key:
                    existing_numbers.add(key)
            else:
                failed += 1
        return imported, duplicates, failed

    def export_contacts(self):
        self._export_contacts(".vcf")

    def export_csv(self):
        self._export_contacts(".csv")

    def _export_contacts(self, extension):
        if not self.keepass_manager.is_database_locked():
            contacts = self.keepass_manager.get_contact_entries()
        else:
            from tkinter import messagebox

            messagebox.showinfo(
                "Cofre fechado",
                "Desbloqueie o cofre para exportar contatos.",
                parent=self.tab_frame,
            )
            return
        path = filedialog.asksaveasfilename(
            parent=self.tab_frame,
            title="Exportar contatos (arquivo não criptografado)",
            defaultextension=extension,
            filetypes=(("vCard", "*.vcf"),)
            if extension == ".vcf"
            else (("CSV", "*.csv"),),
        )
        if not path:
            return
        from tkinter import messagebox

        if not messagebox.askyesno(
            "Exportação sensível",
            "O arquivo exportado não será criptografado. Deseja continuar?",
            parent=self.tab_frame,
        ):
            return
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as output:
                if extension == ".vcf":
                    output.write(export_vcards(contacts))
                else:
                    writer = csv.DictWriter(output, fieldnames=CONTACT_FIELDS)
                    writer.writeheader()
                    writer.writerows(
                        {field: contact[field] for field in CONTACT_FIELDS}
                        for contact in contacts
                    )
        except OSError as error:
            messagebox.showerror(
                "Falha na exportação",
                f"Não foi possível gravar o arquivo: {error}",
                parent=self.tab_frame,
            )
            return
        self.status_bar.update_status("Contatos exportados; proteja o arquivo gerado.")

    def clear_sensitive_view(self):
        self.contacts.clear()
        self._selected_contact = None
        self.tree.delete(*self.tree.get_children())
        self.search_var.set("")
        self.category_var.set("Todas as categorias")
