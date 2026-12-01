"""Image gallery whose source files and previews remain local to the user."""

import io
import os
import tkinter as tk
from tkinter import filedialog, simpledialog

import ttkbootstrap as ttkb
from PIL import Image, ImageOps, ImageTk

from ui.theme_manager import center_window
from utils.image_processing import (
    compress_lossy_jpeg,
    inspect_image,
    optimize_lossless,
)


class ImageGalleryTab:
    def __init__(self, notebook, status_bar, keepass_manager):
        self.notebook = notebook
        self.status_bar = status_bar
        self.keepass_manager = keepass_manager
        self.images = []
        self._preview_image = None

    def create(self):
        self.tab_frame = ttkb.Frame(self.notebook)
        self.notebook.add(self.tab_frame, text="▧ Armazém de Imagens")
        outer = ttkb.Frame(self.tab_frame, padding=12)
        outer.pack(fill="both", expand=True)
        toolbar = ttkb.Frame(outer)
        toolbar.pack(fill="x", pady=(0, 8))
        ttkb.Button(toolbar, text="Importar imagem", command=self.import_image).pack(
            side="left", padx=(0, 5)
        )
        ttkb.Button(
            toolbar,
            text="Compressão com perda…",
            command=self.import_lossy_image,
        ).pack(side="left", padx=5)
        ttkb.Button(toolbar, text="Nova pasta", command=self.create_folder).pack(
            side="left", padx=5
        )
        ttkb.Button(toolbar, text="Visualizar", command=self.preview_selected).pack(
            side="left", padx=5
        )
        ttkb.Button(toolbar, text="Remover", command=self.delete_selected).pack(
            side="left", padx=5
        )

        category_input = ttkb.Frame(outer)
        category_input.pack(fill="x", pady=(0, 6))
        ttkb.Label(category_input, text="Categoria para próxima importação:").pack(
            side="left"
        )
        self.category_input_var = tk.StringVar()
        ttkb.Entry(
            category_input, textvariable=self.category_input_var, width=28
        ).pack(side="left", padx=(8, 0))

        filters = ttkb.Frame(outer)
        filters.pack(fill="x", pady=(0, 8))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.refresh())
        ttkb.Entry(filters, textvariable=self.search_var).pack(
            side="left", fill="x", expand=True, padx=(0, 8)
        )
        self.preserve_metadata_var = tk.BooleanVar(value=True)
        ttkb.Checkbutton(
            filters,
            text="Preservar metadados compatíveis",
            variable=self.preserve_metadata_var,
        ).pack(side="right", padx=(8, 0))
        self.folder_var = tk.StringVar(value="Todas as pastas")
        self.folder_filter = ttkb.Combobox(
            filters,
            textvariable=self.folder_var,
            state="readonly",
            width=28,
            values=("Todas as pastas",),
        )
        self.folder_filter.pack(side="right")
        self.folder_filter.bind("<<ComboboxSelected>>", lambda _event: self.refresh())
        self.category_filter_var = tk.StringVar(value="Todas as categorias")
        self.category_filter = ttkb.Combobox(
            filters,
            textvariable=self.category_filter_var,
            state="readonly",
            width=24,
            values=("Todas as categorias",),
        )
        self.category_filter.pack(side="right", padx=(0, 8))
        self.category_filter.bind("<<ComboboxSelected>>", lambda _event: self.refresh())

        tree_frame = ttkb.Frame(outer)
        tree_frame.pack(fill="both", expand=True)
        self.tree = ttkb.Treeview(
            tree_frame,
            columns=(
                "title",
                "filename",
                "folder",
                "category",
                "format",
                "dimensions",
                "size",
                "date",
            ),
            show="headings",
        )
        columns = (
            ("title", "Nome", 180),
            ("filename", "Arquivo", 200),
            ("folder", "Pasta", 150),
            ("category", "Categoria", 130),
            ("format", "Formato", 80),
            ("dimensions", "Dimensões", 100),
            ("size", "Tamanho", 100),
            ("date", "Adicionado", 145),
        )
        for column, heading, width in columns:
            self.tree.heading(column, text=heading)
            self.tree.column(column, width=width, minwidth=70, anchor="w")
            self.tree.heading(
                column,
                command=lambda key=column: self._sort_by(key),
            )
        scrollbar = ttkb.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        horizontal_scrollbar = ttkb.Scrollbar(
            tree_frame, orient="horizontal", command=self.tree.xview
        )
        self.tree.configure(
            yscrollcommand=scrollbar.set,
            xscrollcommand=horizontal_scrollbar.set,
        )
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        horizontal_scrollbar.pack(side="bottom", fill="x")
        self.tree.bind("<Double-1>", lambda _event: self.preview_selected())
        self._sort_reverse = {}
        self.refresh()

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        if self.keepass_manager.is_database_locked():
            self.images = []
            self.status_bar.update_status(
                "Desbloqueie o cofre para acessar o Armazém de Imagens."
            )
            return
        self.images = self.keepass_manager.get_gallery_images()
        folders = sorted(
            {image["folder"] for image in self.images if image["folder"]}
            | set(self.keepass_manager.get_gallery_folders())
        )
        self.folder_filter.configure(values=("Todas as pastas", *folders))
        categories = sorted(
            {
                image["metadata"].get("image_category", "")
                for image in self.images
                if image["metadata"].get("image_category", "")
            }
        )
        self.category_filter.configure(
            values=("Todas as categorias", *categories)
        )
        query = self.search_var.get().casefold().strip()
        folder = self.folder_var.get()
        category = self.category_filter_var.get()
        for index, item in enumerate(self.images):
            metadata = item["metadata"]
            if query and query not in (
                item["title"]
                + " "
                + item["filename"]
                + " "
                + item["folder"]
                + " "
                + metadata.get("image_category", "")
            ).casefold():
                continue
            if folder != "Todas as pastas" and item["folder"] != folder:
                continue
            if (
                category != "Todas as categorias"
                and metadata.get("image_category", "") != category
            ):
                continue
            size = int(metadata.get("image_size", "0") or 0)
            self.tree.insert(
                "",
                "end",
                iid=str(index),
                values=(
                    item["title"],
                    item["filename"],
                    item["folder"] or "Geral",
                    metadata.get("image_category", ""),
                    metadata.get("image_format", ""),
                    f"{metadata.get('image_width', '?')} × {metadata.get('image_height', '?')}",
                    self._format_size(size),
                    item["entry"].ctime.strftime("%Y-%m-%d %H:%M")
                    if item["entry"].ctime
                    else "",
                ),
            )

    @staticmethod
    def _format_size(size):
        if size < 1024:
            return f"{size} B"
        if size < 1024 * 1024:
            return f"{size / 1024:.1f} KiB"
        return f"{size / (1024 * 1024):.1f} MiB"

    def _sort_by(self, column):
        reverse = self._sort_reverse.get(column, False)
        records = []
        for item in self.tree.get_children():
            value = self.tree.set(item, column)
            records.append((value.casefold(), item))
        for position, (_, item) in enumerate(sorted(records, reverse=reverse)):
            self.tree.move(item, "", position)
        self._sort_reverse[column] = not reverse

    def _selected_image(self):
        selected = self.tree.selection()
        if not selected:
            return None
        try:
            return self.images[int(selected[0])]
        except (IndexError, ValueError):
            return None

    def create_folder(self):
        path = simpledialog.askstring(
            "Nova pasta",
            "Nome da pasta (use / para criar subpastas):",
            parent=self.tab_frame,
        )
        if not path:
            return
        try:
            if not self.keepass_manager.create_gallery_folder(path):
                raise OSError("O cofre não foi aberto; a pasta não foi criada.")
        except (OSError, ValueError) as error:
            from tkinter import messagebox

            messagebox.showerror("Falha ao criar pasta", str(error), parent=self.tab_frame)
            return
        self.refresh()
        self.status_bar.update_status(f"Pasta criada no cofre: {path}")

    def import_image(self):
        path = filedialog.askopenfilename(
            parent=self.tab_frame,
            title="Selecionar imagem",
            filetypes=(
                ("Imagens", "*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tif *.tiff"),
                ("Todos os arquivos", "*.*"),
            ),
        )
        if not path:
            return
        try:
            if os.path.getsize(path) > 50 * 1024 * 1024:
                raise ValueError("O limite de importação é 50 MiB.")
            with open(path, "rb") as source:
                original = source.read()
            optimized, metadata = optimize_lossless(
                original, preserve_metadata=self.preserve_metadata_var.get()
            )
            self._store_image(path, optimized, metadata, len(original))
        except (OSError, ValueError) as error:
            from tkinter import messagebox

            messagebox.showerror("Falha ao importar imagem", str(error), parent=self.tab_frame)

    def import_lossy_image(self):
        path = filedialog.askopenfilename(
            parent=self.tab_frame,
            title="Selecionar imagem para compressão com perda",
            filetypes=(("Imagens", "*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff"),),
        )
        if not path:
            return
        try:
            if os.path.getsize(path) > 50 * 1024 * 1024:
                raise ValueError("O limite de importação é 50 MiB.")
            with open(path, "rb") as source:
                original = source.read()
            inspect_image(original)
            self._show_lossy_preview(path, original)
        except (OSError, ValueError) as error:
            from tkinter import messagebox

            messagebox.showerror("Imagem inválida", str(error), parent=self.tab_frame)

    def _show_lossy_preview(self, path, original):
        window = ttkb.Toplevel(self.tab_frame)
        window.title("Prévia de compressão — original não será alterado")
        center_window(window, 760, 560, parent=self.tab_frame)
        window.transient(self.tab_frame.winfo_toplevel())
        window.grab_set()
        ttkb.Label(
            window,
            text="A conversão JPEG pode alterar cores e transparência. "
            "O arquivo original selecionado não será modificado.",
            wraplength=700,
            justify="left",
        ).pack(fill="x", padx=16, pady=(16, 8))

        preview_frame = ttkb.Frame(window)
        preview_frame.pack(fill="both", expand=True, padx=16)
        original_label = ttkb.Label(preview_frame, text="Original")
        original_label.pack(side="left", fill="both", expand=True, padx=6)
        candidate_label = ttkb.Label(preview_frame, text="JPEG")
        candidate_label.pack(side="left", fill="both", expand=True, padx=6)
        original_photo = self._photo(original, (320, 320))
        original_label.configure(image=original_photo)
        original_label.image = original_photo

        quality = tk.IntVar(value=85)
        info = ttkb.Label(window)
        info.pack(pady=5)
        candidate_photo = None
        candidate_data = None

        def update_preview(_value=None):
            nonlocal candidate_photo, candidate_data
            try:
                candidate_data, metadata = compress_lossy_jpeg(
                    original,
                    quality.get(),
                    preserve_metadata=self.preserve_metadata_var.get(),
                )
                candidate_photo = self._photo(candidate_data, (320, 320))
                candidate_label.configure(image=candidate_photo)
                candidate_label.image = candidate_photo
                info.configure(
                    text=f"Qualidade {quality.get()} — {self._format_size(len(original))} "
                    f"→ {self._format_size(len(candidate_data))} "
                    f"({metadata['width']} × {metadata['height']})"
                )
            except (OSError, ValueError) as error:
                candidate_data = None
                candidate_label.configure(image="", text="Prévia indisponível")
                info.configure(text=f"Falha ao gerar a prévia: {error}")

        ttkb.Scale(
            window, from_=35, to=95, variable=quality, command=update_preview
        ).pack(fill="x", padx=24, pady=4)
        update_preview()

        def accept():
            if candidate_data is not None:
                try:
                    metadata = inspect_image(candidate_data)
                    self._store_image(path, candidate_data, metadata, len(original))
                except (OSError, ValueError) as error:
                    from tkinter import messagebox

                    messagebox.showerror(
                        "Falha ao armazenar imagem",
                        str(error),
                        parent=window,
                    )
                    return
                window.destroy()

        actions = ttkb.Frame(window, padding=12)
        actions.pack(fill="x")
        ttkb.Button(actions, text="Cancelar", command=window.destroy).pack(side="right")
        ttkb.Button(
            actions,
            text="Guardar imagem comprimida",
            command=accept,
            bootstyle="primary",
        ).pack(side="right", padx=(0, 8))

    @staticmethod
    def _photo(data, size):
        with Image.open(io.BytesIO(data)) as image:
            preview = ImageOps.exif_transpose(image)
            preview.thumbnail(size)
            photo = ImageTk.PhotoImage(preview)
            if preview is not image:
                preview.close()
            return photo

    def _store_image(self, path, data, image_metadata, source_size):
        folder = self.folder_var.get()
        if folder == "Todas as pastas":
            folder = ""
        metadata = {
            "gallery_folder": folder,
            "image_category": self.category_input_var.get().strip(),
            "image_format": image_metadata["format"],
            "image_width": image_metadata["width"],
            "image_height": image_metadata["height"],
            "image_size": image_metadata["size"],
            "source_size": str(source_size),
            "metadata_preserved": (
                "when-supported"
                if self.preserve_metadata_var.get()
                else "not-requested"
            ),
        }
        name = os.path.basename(path)
        stored = self.keepass_manager.add_gallery_image(
            os.path.splitext(name)[0], name, data, metadata
        )
        if stored is None:
            raise OSError("O cofre não foi aberto; a imagem não foi armazenada.")
        self.refresh()
        self.status_bar.update_status(
            f"Imagem protegida no KeePass: {self._format_size(source_size)} → "
            f"{self._format_size(len(data))}."
        )

    def preview_selected(self):
        item = self._selected_image()
        if not item:
            return
        try:
            image_data = self.keepass_manager.read_gallery_image(
                item["entry"], item["filename"]
            )
            metadata = inspect_image(image_data)
            photo = self._photo(image_data, (720, 520))
        except (OSError, ValueError) as error:
            from tkinter import messagebox

            messagebox.showerror("Falha ao recuperar imagem", str(error), parent=self.tab_frame)
            return
        window = ttkb.Toplevel(self.tab_frame)
        window.title(item["title"])
        center_window(window, 760, 620, parent=self.tab_frame)
        window.transient(self.tab_frame.winfo_toplevel())
        label = ttkb.Label(window)
        label.pack(fill="both", expand=True, padx=12, pady=12)
        label.configure(image=photo)
        label.image = photo
        ttkb.Label(
            window,
            text=f"{metadata['format']} · {metadata['width']} × {metadata['height']} · "
            f"{self._format_size(len(image_data))}",
        ).pack(pady=(0, 12))

    def delete_selected(self):
        item = self._selected_image()
        if not item:
            return
        from tkinter import messagebox

        if messagebox.askyesno(
            "Remover imagem",
            "Remover a referência da imagem do cofre KeePass? "
            "Um binário não referenciado pode continuar dentro do arquivo KDBX.",
            parent=self.tab_frame,
        ):
            try:
                deleted = self.keepass_manager.delete_gallery_image(item["entry"])
            except (OSError, ValueError) as error:
                messagebox.showerror(
                    "Falha ao remover imagem", str(error), parent=self.tab_frame
                )
                return
            if not deleted:
                return
            self.refresh()
            self.status_bar.update_status("Imagem removida da galeria protegida.")

    def clear_sensitive_view(self):
        self.images.clear()
        self.tree.delete(*self.tree.get_children())
        self._preview_image = None
        self.search_var.set("")
        self.folder_var.set("Todas as pastas")
        self.category_input_var.set("")
        self.category_filter_var.set("Todas as categorias")
