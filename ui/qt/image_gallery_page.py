"""Private Qt image gallery backed only by protected KeePass attachments."""

import hashlib
import io
import os
import uuid
from collections import deque
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageOps
from PySide6.QtCore import QObject, QRunnable, QSize, QThreadPool, QTimer, Qt, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QProgressBar,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ui.qt.image_viewer import ImageViewerDialog
from ui.widgets import MascotWidget
from utils.image_processing import (
    MAX_IMAGE_BYTES,
    MAX_IMAGE_PIXELS,
    compress_lossy_jpeg,
    inspect_image,
    optimize_lossless,
)


_ALL_FOLDERS = "Todas as pastas"
_ALL_CATEGORIES = "Todas as categorias"
_ALL_IMAGES = "Todas as imagens"


class _ImageTaskSignals(QObject):
    thumbnail_ready = Signal(str, int, object, str, str, str)
    image_ready = Signal(str, int, object, object, object, object, object, str)


class _ThumbnailTask(QRunnable):
    def __init__(
        self, identifier, generation, data, original_data, render_thumbnail, signals
    ):
        super().__init__()
        self.identifier = identifier
        self.generation = generation
        self.data = data
        self.original_data = original_data
        self.render_thumbnail = render_thumbnail
        self.signals = signals

    def run(self):
        try:
            if len(self.data) > MAX_IMAGE_BYTES:
                raise ValueError("A imagem excede o limite de 50 MiB.")
            thumbnail = QImage()
            if self.render_thumbnail:
                with Image.open(io.BytesIO(self.data)) as source:
                    if source.width * source.height > MAX_IMAGE_PIXELS:
                        raise ValueError("A imagem excede o limite de 40 megapixels.")
                    if getattr(source, "n_frames", 1) > 1:
                        raise ValueError("Imagens animadas não são suportadas.")
                    image = ImageOps.exif_transpose(source)
                    image.thumbnail((180, 130), Image.Resampling.LANCZOS)
                    rgba = image.convert("RGBA")
                    raw = rgba.tobytes()
                    thumbnail = QImage(
                        raw,
                        rgba.width,
                        rgba.height,
                        rgba.width * 4,
                        QImage.Format.Format_RGBA8888,
                    ).copy()
                    rgba.close()
                    if image is not source:
                        image.close()
            digest = hashlib.sha256(self.data).hexdigest()
            original_digest = (
                hashlib.sha256(self.original_data).hexdigest()
                if self.original_data is not None
                else digest
            )
            self.signals.thumbnail_ready.emit(
                self.identifier,
                self.generation,
                thumbnail,
                digest,
                original_digest,
                "",
            )
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            self.signals.thumbnail_ready.emit(
                self.identifier,
                self.generation,
                QImage(),
                "",
                "",
                str(error),
            )


class _ProcessImageTask(QRunnable):
    def __init__(
        self,
        job_id,
        generation,
        path,
        mode,
        quality,
        preserve_metadata,
        signals,
    ):
        super().__init__()
        self.job_id = job_id
        self.generation = generation
        self.path = path
        self.mode = mode
        self.quality = quality
        self.preserve_metadata = preserve_metadata
        self.signals = signals

    @staticmethod
    def _preview_image(data):
        with Image.open(io.BytesIO(data)) as source:
            image = ImageOps.exif_transpose(source)
            image.thumbnail((440, 300), Image.Resampling.LANCZOS)
            rgba = image.convert("RGBA")
            raw = rgba.tobytes()
            preview = QImage(
                raw,
                rgba.width,
                rgba.height,
                rgba.width * 4,
                QImage.Format.Format_RGBA8888,
            ).copy()
            rgba.close()
            if image is not source:
                image.close()
            return preview

    def run(self):
        try:
            file_size = os.path.getsize(self.path)
            if file_size > MAX_IMAGE_BYTES:
                raise ValueError("O limite de importação é 50 MiB.")
            with open(self.path, "rb") as source:
                original = source.read(MAX_IMAGE_BYTES + 1)
            if len(original) > MAX_IMAGE_BYTES:
                raise ValueError("O limite de importação é 50 MiB.")
            original_metadata = inspect_image(original)
            stat = os.stat(self.path)
            if self.mode == "lossy":
                candidate, candidate_metadata = compress_lossy_jpeg(
                    original,
                    self.quality,
                    preserve_metadata=self.preserve_metadata,
                )
            else:
                candidate, candidate_metadata = optimize_lossless(
                    original,
                    preserve_metadata=self.preserve_metadata,
                )
            result = {
                "path": self.path,
                "mode": self.mode,
                "source_created_at": datetime.fromtimestamp(
                    stat.st_ctime
                ).astimezone().isoformat(timespec="seconds"),
                "source_modified_at": datetime.fromtimestamp(
                    stat.st_mtime
                ).astimezone().isoformat(timespec="seconds"),
                "original_sha256": hashlib.sha256(original).hexdigest(),
                "optimized_sha256": hashlib.sha256(candidate).hexdigest(),
            }
            original_preview = self._preview_image(original)
            candidate_preview = self._preview_image(candidate)
            self.signals.image_ready.emit(
                self.job_id,
                self.generation,
                original,
                candidate,
                (original_metadata, candidate_metadata),
                (original_preview, candidate_preview),
                result,
                "",
            )
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            self.signals.image_ready.emit(
                self.job_id,
                self.generation,
                None,
                None,
                None,
                None,
                None,
                str(error),
            )


class _ImportPreviewDialog(QDialog):
    def __init__(
        self,
        path,
        original,
        candidate,
        metadata,
        previews,
        mode,
        quality,
        parent=None,
    ):
        super().__init__(parent)
        self._original = original
        self._candidate = candidate
        self._accepted_data = None
        self._accepted_original = None
        original_metadata, candidate_metadata = metadata
        original_preview, candidate_preview = previews
        self.setWindowTitle("Comparar imagem — original preservada")
        self.resize(960, 620)
        layout = QVBoxLayout(self)
        message = QLabel(
            "A imagem de origem não será alterada. O original também ficará dentro "
            "do cofre quando a otimização produzir uma versão diferente."
        )
        message.setWordWrap(True)
        layout.addWidget(message)
        previews_row = QHBoxLayout()
        self.original_label = QLabel("Original")
        self.original_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.candidate_label = QLabel("Candidato")
        self.candidate_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.original_label.setPixmap(QPixmap.fromImage(original_preview))
        self.candidate_label.setPixmap(QPixmap.fromImage(candidate_preview))
        previews_row.addWidget(self.original_label, 1)
        previews_row.addWidget(self.candidate_label, 1)
        layout.addLayout(previews_row, 1)

        self.title_entry = QLineEdit(Path(path).stem)
        self.title_entry.setPlaceholderText("Nome da imagem na galeria")
        layout.addWidget(self.title_entry)
        original_size = len(original)
        candidate_size = len(candidate)
        delta = original_size - candidate_size
        percent = (delta * 100 / original_size) if original_size else 0
        compression_label = (
            "sem redução de tamanho"
            if delta == 0
            else f"{'redução' if delta > 0 else 'aumento'} de {abs(percent):.1f}%"
        )
        mode_label = (
            f"JPEG com perdas, qualidade {quality}"
            if mode == "lossy"
            else "otimização sem perdas"
        )
        layout.addWidget(
            QLabel(
                f"{mode_label} · {original_metadata['format']} "
                f"{original_metadata['width']} × {original_metadata['height']} · "
                f"{_format_size(original_size)} → {_format_size(candidate_size)} "
                f"({compression_label}) · resultado {candidate_metadata['format']}"
            )
        )
        if candidate_size > original_size:
            layout.addWidget(
                QLabel(
                    "O candidato ocupa mais espaço. Será possível guardar o original "
                    "sem recompressão, mas não será adicionada uma versão maior."
                )
            )
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText(
            "Guardar no cofre"
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._metadata = {
            "original": original_metadata,
            "optimized": candidate_metadata,
        }

    def _accept(self):
        if not self.title_entry.text().strip():
            QMessageBox.warning(self, "Nome obrigatório", "Informe um nome para a imagem.")
            return
        if len(self._candidate) > len(self._original):
            self._accepted_data = self._original
            self._accepted_original = None
        else:
            self._accepted_data = self._candidate
            self._accepted_original = (
                self._original if self._candidate != self._original else None
            )
        super().accept()

    def values(self):
        return {
            "title": self.title_entry.text().strip(),
            "optimized": self._accepted_data,
            "original": self._accepted_original,
            "metadata": self._metadata,
        }

    def clear_sensitive_data(self, reject=True):
        self._original = None
        self._candidate = None
        self._accepted_data = None
        self._accepted_original = None
        self.original_label.clear()
        self.candidate_label.clear()
        if reject:
            self.reject()


class _OrganizeImageDialog(QDialog):
    def __init__(self, title, folder, category, known_folders, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Organizar imagem")
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.title_entry = QLineEdit(title)
        self.folder_entry = QComboBox()
        self.folder_entry.setEditable(True)
        self.folder_entry.addItem("")
        self.folder_entry.addItems(sorted(set(known_folders)))
        self.folder_entry.setCurrentText(folder)
        self.category_entry = QLineEdit(category)
        form.addRow("Nome:", self.title_entry)
        form.addRow("Pasta (use / para subpastas):", self.folder_entry)
        form.addRow("Categoria:", self.category_entry)
        layout.addLayout(form)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def values(self):
        return (
            self.title_entry.text().strip(),
            self.folder_entry.currentText().strip(),
            self.category_entry.text().strip(),
        )


class ImageGalleryPage(QWidget):
    """Browse, optimize, and view photos stored inside the existing KDBX vault."""

    def __init__(self, keepass_manager, notify_action=None, parent=None):
        super().__init__(parent)
        self.manager = keepass_manager
        self.notify_action = notify_action
        self.images = []
        self._filtered_images = []
        self._generation = 0
        self._thumbnail_queue = deque()
        self._pending_paths = deque()
        self._job_options = None
        self._active_import_dialog = None
        self._active_viewer = None
        self._thumbnail_tasks = {}
        self._process_task = None
        self._signals = _ImageTaskSignals(self)
        self._signals.thumbnail_ready.connect(self._thumbnail_ready)
        self._signals.image_ready.connect(self._image_processed)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(2)
        self._thumbnail_timer = QTimer(self)
        self._thumbnail_timer.setSingleShot(True)
        self._thumbnail_timer.timeout.connect(self._load_next_thumbnail)
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        heading_row = QHBoxLayout()
        heading_row.setSpacing(12)
        self.mascot_badge = MascotWidget("photos", size=48, parent=self)
        heading_row.addWidget(self.mascot_badge)
        heading = QLabel("Armazenamento de Imagens")
        heading.setObjectName("pageTitle")
        heading_row.addWidget(heading)
        heading_row.addStretch(1)
        layout.addLayout(heading_row)
        layout.addWidget(
            QLabel(
                "Imagens, originais, miniaturas e metadados permanecem no cofre KeePass; "
                "nenhum arquivo temporário de imagem é criado em disco."
            )
        )

        actions = QGridLayout()
        actions.setHorizontalSpacing(8)
        actions.setVerticalSpacing(6)
        self.import_button = QPushButton("Importar / otimizar sem perdas")
        self.import_button.clicked.connect(lambda: self.import_images("lossless"))
        self.lossy_button = QPushButton("Importar com perdas…")
        self.lossy_button.clicked.connect(lambda: self.import_images("lossy"))
        self.folder_button = QPushButton("Nova pasta")
        self.folder_button.clicked.connect(self.create_folder)
        self.organize_button = QPushButton("Renomear / mover")
        self.organize_button.clicked.connect(self.organize_selected)
        self.view_button = QPushButton("Visualizar")
        self.view_button.clicked.connect(self.view_selected)
        self.delete_button = QPushButton("Excluir")
        self.delete_button.clicked.connect(self.delete_selected)
        self.refresh_button = QPushButton("Atualizar")
        self.refresh_button.clicked.connect(self.refresh)
        action_buttons = (
            self.import_button,
            self.lossy_button,
            self.folder_button,
            self.organize_button,
            self.view_button,
            self.delete_button,
            self.refresh_button,
        )
        for index, button in enumerate(action_buttons):
            actions.addWidget(button, index // 4, index % 4)
        for column in range(4):
            actions.setColumnStretch(column, 1)
        layout.addLayout(actions)

        filters = QGridLayout()
        filters.setHorizontalSpacing(8)
        filters.setVerticalSpacing(6)
        self.search_entry = QLineEdit()
        self.search_entry.setPlaceholderText(
            "Pesquisar nome, arquivo, pasta, categoria ou formato"
        )
        self.search_entry.textChanged.connect(self._populate_views)
        filters.addWidget(self.search_entry, 0, 0, 1, 2)
        self.folder_filter = QComboBox()
        self.folder_filter.addItem(_ALL_FOLDERS)
        self.folder_filter.currentIndexChanged.connect(self._populate_views)
        filters.addWidget(self.folder_filter, 0, 2)
        self.category_filter = QComboBox()
        self.category_filter.addItem(_ALL_CATEGORIES)
        self.category_filter.currentIndexChanged.connect(self._populate_views)
        filters.addWidget(self.category_filter, 0, 3, 1, 2)
        self.sort_combo = QComboBox()
        self.sort_combo.addItem("Nome", "name")
        self.sort_combo.addItem("Data de criação", "created")
        self.sort_combo.addItem("Data de importação", "imported")
        self.sort_combo.addItem("Data de modificação", "modified")
        self.sort_combo.currentIndexChanged.connect(self._populate_views)
        filters.addWidget(self.sort_combo, 1, 0, 1, 2)
        self.sort_order = QPushButton("↑")
        self.sort_order.setToolTip("Alternar ordem crescente/decrescente")
        self.sort_order.setCheckable(True)
        self.sort_order.toggled.connect(self._populate_views)
        filters.addWidget(self.sort_order, 1, 2)
        self.duplicates_only = QCheckBox("Duplicadas")
        self.duplicates_only.toggled.connect(self._populate_views)
        filters.addWidget(self.duplicates_only, 1, 3)
        self.view_mode = QComboBox()
        self.view_mode.addItem("Miniaturas")
        self.view_mode.addItem("Detalhes")
        self.view_mode.currentIndexChanged.connect(self._switch_view)
        filters.addWidget(self.view_mode, 1, 4)
        for column, stretch in enumerate((2, 1, 1, 1, 1)):
            filters.setColumnStretch(column, stretch)
        layout.addLayout(filters)

        self.state_label = QLabel()
        layout.addWidget(self.state_label)
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        layout.addWidget(self.progress)
        self.views = QStackedWidget()
        self.thumbnails = QListWidget()
        self.thumbnails.setViewMode(QListWidget.ViewMode.IconMode)
        self.thumbnails.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.thumbnails.setMovement(QListWidget.Movement.Static)
        self.thumbnails.setIconSize(QSize(180, 130))
        self.thumbnails.setGridSize(QSize(210, 170))
        self.thumbnails.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.thumbnails.itemDoubleClicked.connect(lambda _item: self.view_selected())
        self.thumbnails.currentItemChanged.connect(
            lambda _current, _previous: self._update_action_state()
        )
        self.views.addWidget(self.thumbnails)

        self.details_table = QTableWidget(0, 8)
        self.details_table.setHorizontalHeaderLabels(
            ("Nome", "Pasta", "Categoria", "Formato", "Dimensões", "Tamanho", "Importada", "Duplicada")
        )
        self.details_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.details_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.details_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.details_table.horizontalHeader().setStretchLastSection(True)
        self.details_table.itemDoubleClicked.connect(lambda _item: self.view_selected())
        self.details_table.itemSelectionChanged.connect(self._update_action_state)
        self.views.addWidget(self.details_table)
        layout.addWidget(self.views, 1)

    def _vault_unlocked(self):
        return not self.manager.is_database_locked()

    def refresh(self):
        selected_id = self._selected_image_id()
        self._generation += 1
        self._thumbnail_queue.clear()
        self._thumbnail_timer.stop()
        unlocked = self._vault_unlocked()
        for button in (
            self.import_button,
            self.lossy_button,
            self.folder_button,
            self.organize_button,
            self.view_button,
            self.delete_button,
        ):
            button.setEnabled(unlocked)
        if not unlocked:
            self.clear_sensitive_data()
            self.state_label.setText(
                "Cofre bloqueado. Desbloqueie-o para acessar as imagens."
            )
            return
        self.images = self.manager.get_gallery_images()
        self.state_label.setText(
            f"{len(self.images)} imagem(ns) protegida(s) no cofre KeePass "
            "(grupo FortiCore Imagens)."
        )
        self._update_filters()
        self._populate_views()
        self._thumbnail_queue = deque((image, self._generation) for image in self.images)
        if self._thumbnail_queue:
            self._thumbnail_timer.start(0)
        if selected_id:
            self._select_image(selected_id)
        self._update_action_state()

    def _update_filters(self):
        selected_folder = self.folder_filter.currentText()
        selected_category = self.category_filter.currentText()
        folders = set(self.manager.get_gallery_folders())
        folders.update(image["folder"] for image in self.images if image["folder"])
        categories = {
            image["metadata"].get("image_category", "")
            for image in self.images
            if image["metadata"].get("image_category", "")
        }
        self.folder_filter.blockSignals(True)
        self.folder_filter.clear()
        self.folder_filter.addItem(_ALL_FOLDERS)
        self.folder_filter.addItems(sorted(folders, key=str.casefold))
        self.folder_filter.setCurrentIndex(
            max(0, self.folder_filter.findText(selected_folder))
        )
        self.folder_filter.blockSignals(False)
        self.category_filter.blockSignals(True)
        self.category_filter.clear()
        self.category_filter.addItem(_ALL_CATEGORIES)
        self.category_filter.addItems(sorted(categories, key=str.casefold))
        self.category_filter.setCurrentIndex(
            max(0, self.category_filter.findText(selected_category))
        )
        self.category_filter.blockSignals(False)

    def _duplicate_ids(self):
        groups = {}
        for image in self.images:
            metadata = image["metadata"]
            digest = metadata.get("gallery_original_sha256") or metadata.get(
                "image_sha256", ""
            )
            if digest:
                groups.setdefault(digest, []).append(image["id"] or str(id(image["entry"])))
        return {
            identifier
            for identifiers in groups.values()
            if len(identifiers) > 1
            for identifier in identifiers
        }

    def _sort_key(self, image):
        metadata = image["metadata"]
        sort_field = self.sort_combo.currentData()
        if sort_field == "created":
            value = metadata.get("gallery_source_created_at") or image.get("created", "")
        elif sort_field == "imported":
            value = metadata.get("gallery_imported_at") or image.get("created", "")
        elif sort_field == "modified":
            value = metadata.get("gallery_source_modified_at") or image.get("modified", "")
        else:
            value = image["title"]
        return str(value).casefold()

    def _populate_views(self, *_args):
        if not self._vault_unlocked():
            self.thumbnails.clear()
            self.details_table.setRowCount(0)
            return
        query = self.search_entry.text().casefold().strip()
        folder = self.folder_filter.currentText()
        category = self.category_filter.currentText()
        duplicates = self._duplicate_ids()
        matching = []
        for image in self.images:
            metadata = image["metadata"]
            identifier = image["id"] or str(id(image["entry"]))
            duplicate = identifier in duplicates
            searchable = " ".join(
                (
                    image["title"],
                    image["filename"],
                    image["folder"],
                    metadata.get("image_category", ""),
                    metadata.get("image_format", ""),
                )
            ).casefold()
            if query and query not in searchable:
                continue
            if folder != _ALL_FOLDERS and image["folder"] != folder:
                continue
            if (
                category != _ALL_CATEGORIES
                and metadata.get("image_category", "") != category
            ):
                continue
            if self.duplicates_only.isChecked() and not duplicate:
                continue
            matching.append(image)
        matching.sort(key=self._sort_key, reverse=self.sort_order.isChecked())
        self._filtered_images = matching
        self._fill_thumbnail_list(matching, duplicates)
        self._fill_details_table(matching, duplicates)
        self._update_action_state()

    def _fill_thumbnail_list(self, images, duplicates):
        self.thumbnails.clear()
        for image in images:
            identifier = image["id"] or str(id(image["entry"]))
            name = image["title"]
            if identifier in duplicates:
                name += "\nPossível duplicada"
            item = QListWidgetItem(name)
            item.setData(Qt.ItemDataRole.UserRole, identifier)
            item.setToolTip(
                f"{image['filename']} · "
                f"{image['metadata'].get('image_format', 'Imagem')}"
            )
            thumbnail = image.get("thumbnail")
            if thumbnail is not None and not thumbnail.isNull():
                item.setIcon(QPixmap.fromImage(thumbnail))
            self.thumbnails.addItem(item)

    def _load_next_thumbnail(self):
        if not self._thumbnail_queue or not self._vault_unlocked():
            return
        image, generation = self._thumbnail_queue.popleft()
        try:
            optimized_filename = image["metadata"].get(
                "gallery_optimized_filename", image["filename"]
            )
            data = self.manager.read_gallery_image(
                image["entry"],
                optimized_filename,
            )
            original_filename = image["metadata"].get("gallery_original_filename", "")
            original_data = (
                self.manager.read_gallery_image(image["entry"], original_filename)
                if original_filename
                else None
            )
        except (OSError, ValueError, RuntimeError) as error:
            self.state_label.setText(f"Miniatura indisponível: {error}")
            self._thumbnail_timer.start(0)
            return
        identifier = image["id"] or str(id(image["entry"]))
        visible_ids = {
            self.thumbnails.item(index).data(Qt.ItemDataRole.UserRole)
            for index in range(self.thumbnails.count())
        }
        task = _ThumbnailTask(
            identifier,
            generation,
            data,
            original_data,
            identifier in visible_ids,
            self._signals,
        )
        self._thumbnail_tasks[identifier] = task
        self._pool.start(task)
        self._thumbnail_timer.start(0)

    def _thumbnail_ready(
        self, identifier, generation, image, digest, original_digest, error
    ):
        self._thumbnail_tasks.pop(identifier, None)
        if generation != self._generation or not self._vault_unlocked():
            return
        if error:
            if not self._thumbnail_queue:
                self._populate_views()
            return
        target = next(
            (
                item
                for item in self.images
                if (item["id"] or str(id(item["entry"]))) == identifier
            ),
            None,
        )
        if target is not None:
            target["metadata"].setdefault("image_sha256", digest)
            target["metadata"].setdefault(
                "gallery_original_sha256", original_digest
            )
            target["thumbnail"] = image
        for index in range(self.thumbnails.count()):
            item = self.thumbnails.item(index)
            if item.data(Qt.ItemDataRole.UserRole) == identifier:
                if not image.isNull():
                    item.setIcon(QPixmap.fromImage(image))
                break
        if not self._thumbnail_queue:
            if self.duplicates_only.isChecked():
                self._populate_views()
            else:
                duplicates = self._duplicate_ids()
                for index in range(self.thumbnails.count()):
                    item = self.thumbnails.item(index)
                    identifier = item.data(Qt.ItemDataRole.UserRole)
                    image_item = next(
                        (
                            candidate
                            for candidate in self._filtered_images
                            if (candidate["id"] or str(id(candidate["entry"])))
                            == identifier
                        ),
                        None,
                    )
                    if image_item is None:
                        continue
                    name = image_item["title"]
                    if identifier in duplicates:
                        name += "\nPossível duplicada"
                    item.setText(name)
                for row in range(self.details_table.rowCount()):
                    identifier = self.details_table.item(
                        row, 0
                    ).data(Qt.ItemDataRole.UserRole)
                    self.details_table.item(row, 7).setText(
                        "Sim" if identifier in duplicates else ""
                    )

    def _fill_details_table(self, images, duplicates):
        self.details_table.setRowCount(0)
        for image in images:
            metadata = image["metadata"]
            identifier = image["id"] or str(id(image["entry"]))
            row = self.details_table.rowCount()
            self.details_table.insertRow(row)
            width = metadata.get("image_width", "?")
            height = metadata.get("image_height", "?")
            size = int(metadata.get("image_optimized_size", metadata.get("image_size", "0")) or 0)
            values = (
                image["title"],
                image["folder"] or "Geral",
                metadata.get("image_category", ""),
                metadata.get("image_format", "Desconhecido"),
                f"{width} × {height}",
                _format_size(size),
                metadata.get("gallery_imported_at", ""),
                "Sim" if identifier in duplicates else "",
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, identifier)
                self.details_table.setItem(row, column, item)
        self.details_table.resizeColumnsToContents()

    def _switch_view(self, index):
        self.views.setCurrentIndex(index)
        self._update_action_state()

    def _selected_image_id(self):
        if self.views.currentIndex() == 0:
            item = self.thumbnails.currentItem()
            return item.data(Qt.ItemDataRole.UserRole) if item else None
        row = self.details_table.currentRow()
        item = self.details_table.item(row, 0) if row >= 0 else None
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _selected_image(self):
        identifier = self._selected_image_id()
        return next(
            (
                image
                for image in self._filtered_images
                if (image["id"] or str(id(image["entry"]))) == identifier
            ),
            None,
        )

    def _select_image(self, identifier):
        if self.views.currentIndex() == 0:
            for row in range(self.thumbnails.count()):
                item = self.thumbnails.item(row)
                if item.data(Qt.ItemDataRole.UserRole) == identifier:
                    self.thumbnails.setCurrentItem(item)
                    return
        else:
            for row in range(self.details_table.rowCount()):
                item = self.details_table.item(row, 0)
                if item.data(Qt.ItemDataRole.UserRole) == identifier:
                    self.details_table.selectRow(row)
                    return

    def _update_action_state(self, *_args):
        selected = self._selected_image() is not None
        for button in (self.organize_button, self.view_button, self.delete_button):
            button.setEnabled(selected and self._vault_unlocked())

    def _switch_view_mode(self, index):
        self.views.setCurrentIndex(index)
        self._update_action_state()

    def create_folder(self):
        if not self._vault_unlocked():
            self.refresh()
            return
        path, accepted = QInputDialog.getText(
            self,
            "Nova pasta",
            "Nome da pasta (use / para criar subpastas):",
        )
        if not accepted or not path.strip():
            return
        try:
            if not self.manager.create_gallery_folder(path.strip()):
                raise OSError("O cofre não confirmou a criação da pasta.")
        except (OSError, ValueError, RuntimeError) as error:
            self._show_error("Falha ao criar pasta", str(error))
            return
        self.refresh()
        self._notify(f"Pasta criada no cofre: {path.strip()}", "notification")

    def import_images(self, mode):
        if not self._vault_unlocked():
            self.refresh()
            return
        paths, _selected_filter = QFileDialog.getOpenFileNames(
            self,
            "Importar imagens para o cofre",
            "",
            "Imagens (*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tif *.tiff);;Todos os arquivos (*)",
        )
        if not paths:
            return
        quality = 85
        if mode == "lossy":
            quality, accepted = QInputDialog.getInt(
                self,
                "Compressão JPEG com perdas",
                "Qualidade JPEG (35–95):",
                85,
                35,
                95,
            )
            if not accepted:
                return
        category, accepted = QInputDialog.getText(
            self,
            "Categoria das imagens",
            "Categoria para esta importação (opcional):",
        )
        if not accepted:
            return
        self._pending_paths = deque(paths)
        self._job_options = {
            "mode": mode,
            "quality": quality,
            "preserve_metadata": True,
            "folder": (
                ""
                if self.folder_filter.currentText() == _ALL_FOLDERS
                else self.folder_filter.currentText()
            ),
            "category": category.strip(),
        }
        self._start_import_job()

    def _start_import_job(self):
        if not self._pending_paths or not self._vault_unlocked():
            self._pending_paths.clear()
            self.progress.setVisible(False)
            return
        path = self._pending_paths.popleft()
        self._process_task = None
        job_id = uuid.uuid4().hex
        generation = self._generation
        task = _ProcessImageTask(
            job_id,
            generation,
            path,
            self._job_options["mode"],
            self._job_options["quality"],
            self._job_options["preserve_metadata"],
            self._signals,
        )
        self._process_task = task
        self.progress.setRange(0, 0)
        self.progress.setFormat(f"Preparando {Path(path).name}...")
        self.progress.setVisible(True)
        self._active_job_id = job_id
        self._pool.start(task)

    def _image_processed(
        self,
        job_id,
        generation,
        original,
        candidate,
        metadata,
        previews,
        task_result,
        error,
    ):
        if job_id != getattr(self, "_active_job_id", None):
            return
        self._process_task = None
        if generation != self._generation or not self._vault_unlocked():
            self._pending_paths.clear()
            self.progress.setVisible(False)
            return
        if error:
            QMessageBox.warning(self, "Imagem não importada", error)
            self._start_import_job()
            return
        path = task_result.get("path", "")
        dialog = _ImportPreviewDialog(
            path,
            original,
            candidate,
            metadata,
            previews,
            self._job_options["mode"],
            self._job_options["quality"],
            self,
        )
        self._active_import_dialog = dialog
        if dialog.exec() == QDialog.DialogCode.Accepted and self._vault_unlocked():
            values = dialog.values()
            self._store_image(
                path,
                values["title"],
                values["optimized"],
                values["original"],
                task_result,
                metadata,
            )
        dialog.clear_sensitive_data(reject=False)
        self._active_import_dialog = None
        self._start_import_job()

    def _store_image(
        self,
        path,
        title,
        optimized,
        original,
        task_result,
        metadata_pair,
    ):
        original_metadata, optimized_metadata = metadata_pair
        optimized_metadata = inspect_image(optimized)
        if original is None:
            original_metadata = optimized_metadata
        options = self._job_options
        imported_at = datetime.now().astimezone().isoformat(timespec="seconds")
        selected_size = len(original) if original is not None else len(optimized)
        if original is None:
            original_size = selected_size
            original_hash = hashlib.sha256(optimized).hexdigest()
        else:
            original_size = len(original)
            original_hash = task_result["original_sha256"]
        category = options["category"]
        metadata = {
            "gallery_folder": options["folder"],
            "image_category": category,
            "image_format": optimized_metadata["format"],
            "image_width": optimized_metadata["width"],
            "image_height": optimized_metadata["height"],
            "image_size": str(len(optimized)),
            "image_optimized_size": str(len(optimized)),
            "image_original_size": str(original_size),
            "source_size": str(original_size),
            "image_sha256": hashlib.sha256(optimized).hexdigest(),
            "gallery_original_sha256": original_hash,
            "gallery_imported_at": imported_at,
            "gallery_source_created_at": task_result["source_created_at"],
            "gallery_source_modified_at": task_result["source_modified_at"],
            "gallery_metadata_preserved": "when-supported",
            "gallery_compression": self._job_options["mode"],
            "gallery_original_format": original_metadata["format"],
        }
        try:
            stored = self.manager.add_gallery_image(
                title,
                Path(path).name,
                optimized,
                metadata,
                original_data=original,
            )
            if stored is None:
                raise OSError("O cofre não confirmou o armazenamento da imagem.")
        except (OSError, ValueError, RuntimeError) as error:
            self._show_error("Falha ao armazenar imagem", str(error))
            return
        self.refresh()
        self._notify(
            f"Imagem protegida no KeePass: {_format_size(original_size)} → "
            f"{_format_size(len(optimized))}.",
            "entry_saved",
        )

    def organize_selected(self):
        image = self._selected_image()
        if not image or not self._vault_unlocked():
            return
        dialog = _OrganizeImageDialog(
            image["title"],
            image["folder"],
            image["metadata"].get("image_category", ""),
            self.manager.get_gallery_folders(),
            self,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        title, folder, category = dialog.values()
        if not title:
            self._show_error("Nome obrigatório", "Informe um nome para a imagem.")
            return
        metadata = dict(image["metadata"])
        metadata["image_category"] = category
        try:
            if not self.manager.update_gallery_image(
                image["entry"],
                title=title,
                folder=folder,
                metadata=metadata,
            ):
                raise OSError("O cofre não confirmou a alteração.")
        except (OSError, ValueError, RuntimeError) as error:
            self._show_error("Falha ao organizar imagem", str(error))
            return
        self.refresh()
        self._notify("Imagem renomeada ou movida.", "entry_saved")

    def view_selected(self):
        image = self._selected_image()
        if not image or not self._vault_unlocked():
            return
        index = next(
            (i for i, current in enumerate(self._filtered_images) if current is image),
            0,
        )
        viewer = ImageViewerDialog(
            self.manager, self._filtered_images, index, self
        )
        self._active_viewer = viewer
        viewer.exec()
        self._active_viewer = None

    def delete_selected(self):
        image = self._selected_image()
        if not image:
            return
        answer = QMessageBox.warning(
            self,
            "Excluir imagem",
            "Remover a imagem do cofre KeePass? Imagens binárias não referenciadas "
            "podem permanecer no arquivo até manutenção do banco.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            if not self.manager.delete_gallery_image(image["entry"]):
                raise OSError("O cofre não confirmou a exclusão.")
        except (OSError, ValueError, RuntimeError) as error:
            self._show_error("Falha ao excluir imagem", str(error))
            return
        self.refresh()
        self._notify("Imagem removida da galeria protegida.", "notification")

    def clear_sensitive_data(self):
        self._generation += 1
        self._pending_paths.clear()
        self._thumbnail_queue.clear()
        self._thumbnail_timer.stop()
        self.images.clear()
        self._filtered_images.clear()
        self.thumbnails.clear()
        self.details_table.setRowCount(0)
        self.search_entry.clear()
        self._active_job_id = None
        self._process_task = None
        self.progress.setVisible(False)
        self.folder_filter.blockSignals(True)
        self.folder_filter.clear()
        self.folder_filter.addItem(_ALL_FOLDERS)
        self.folder_filter.blockSignals(False)
        self.category_filter.blockSignals(True)
        self.category_filter.clear()
        self.category_filter.addItem(_ALL_CATEGORIES)
        self.category_filter.blockSignals(False)
        if self._active_import_dialog is not None:
            self._active_import_dialog.clear_sensitive_data()
            self._active_import_dialog = None
        if self._active_viewer is not None:
            self._active_viewer.clear_sensitive_data()
            self._active_viewer = None
        self.state_label.setText("Imagens removidas da memória da interface.")

    def _show_error(self, title, message):
        QMessageBox.critical(self, title, message)

    def _notify(self, message, sound_event):
        if self.notify_action is not None:
            self.notify_action(message, sound_event)
        else:
            self.state_label.setText(message)


def _format_size(size):
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KiB"
    return f"{size / (1024 * 1024):.1f} MiB"
