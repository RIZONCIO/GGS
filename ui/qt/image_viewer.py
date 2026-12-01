"""Memory-only Qt image viewer with progressive decode and zoom controls."""

import io

from PIL import Image, ImageOps
from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
)

from utils.image_processing import MAX_IMAGE_BYTES, MAX_IMAGE_PIXELS


class _DecodeSignals(QObject):
    complete = Signal(str, object, str)


class _DecodeImageTask(QRunnable):
    def __init__(self, token, image_data, maximum_size):
        super().__init__()
        self.token = token
        self.image_data = image_data
        self.maximum_size = maximum_size
        self.signals = _DecodeSignals()

    def run(self):
        try:
            if not self.image_data or len(self.image_data) > MAX_IMAGE_BYTES:
                raise ValueError("A imagem está vazia ou excede o limite de 50 MiB.")
            with Image.open(io.BytesIO(self.image_data)) as source:
                if source.width * source.height > MAX_IMAGE_PIXELS:
                    raise ValueError("A imagem excede o limite de 40 megapixels.")
                if getattr(source, "n_frames", 1) > 1:
                    raise ValueError("Imagens animadas não podem ser visualizadas.")
                image = ImageOps.exif_transpose(source)
                image.thumbnail(self.maximum_size, Image.Resampling.LANCZOS)
                rgba = image.convert("RGBA")
                raw = rgba.tobytes()
                rendered = QImage(
                    raw,
                    rgba.width,
                    rgba.height,
                    rgba.width * 4,
                    QImage.Format.Format_RGBA8888,
                ).copy()
                rgba.close()
            self.signals.complete.emit(self.token, rendered, "")
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            self.signals.complete.emit(self.token, QImage(), str(error))


class ImageViewerDialog(QDialog):
    """Render protected KeePass attachment bytes in memory only."""

    def __init__(self, manager, images, start_index=0, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.images = list(images)
        self.index = max(0, min(start_index, len(self.images) - 1))
        self._generation = 0
        self._current_data = None
        self._original_data = None
        self._optimized_data = None
        self._current_is_original = False
        self._fit_mode = True
        self._zoom = 1.0
        self._active_task = None
        self._pool = QThreadPool(self)
        self.setWindowTitle("Visualizador de imagens")
        self.resize(920, 680)

        layout = QVBoxLayout(self)
        self.title = QLabel()
        self.title.setObjectName("pageTitle")
        layout.addWidget(self.title)
        self.image_label = QLabel("Carregando imagem...")
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setMinimumSize(320, 240)
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroll_area.setWidget(self.image_label)
        layout.addWidget(self.scroll_area, 1)
        self.details = QLabel()
        self.details.setWordWrap(True)
        layout.addWidget(self.details)

        controls = QHBoxLayout()
        self.previous_button = QPushButton("Anterior")
        self.previous_button.clicked.connect(lambda: self._navigate(-1))
        self.next_button = QPushButton("Próxima")
        self.next_button.clicked.connect(lambda: self._navigate(1))
        self.zoom_out_button = QPushButton("−")
        self.zoom_out_button.clicked.connect(lambda: self._change_zoom(0.8))
        self.zoom_in_button = QPushButton("+")
        self.zoom_in_button.clicked.connect(lambda: self._change_zoom(1.25))
        self.fit_button = QPushButton("Ajustar à janela")
        self.fit_button.clicked.connect(self._fit)
        self.version_button = QPushButton("Ver original")
        self.version_button.clicked.connect(self._toggle_version)
        close_button = QPushButton("Fechar")
        close_button.clicked.connect(self.accept)
        for button in (
            self.previous_button,
            self.next_button,
            self.zoom_out_button,
            self.zoom_in_button,
            self.fit_button,
            self.version_button,
            close_button,
        ):
            controls.addWidget(button)
        layout.addLayout(controls)
        self._load_current()

    def _current_item(self):
        return self.images[self.index]

    def _available_versions(self):
        metadata = self._current_item()["metadata"]
        original_filename = metadata.get("gallery_original_filename", "")
        return bool(original_filename), original_filename

    def _load_current(self):
        if not self.images or self.manager.is_database_locked():
            self.clear_sensitive_data()
            return
        self._generation += 1
        generation = self._generation
        item = self._current_item()
        metadata = item["metadata"]
        optimized_filename = metadata.get(
            "gallery_optimized_filename", item["filename"]
        )
        original_exists, original_filename = self._available_versions()
        try:
            self._optimized_data = self.manager.read_gallery_image(
                item["entry"], optimized_filename
            )
            self._original_data = (
                self.manager.read_gallery_image(item["entry"], original_filename)
                if original_exists
                else self._optimized_data
            )
        except (OSError, ValueError, RuntimeError) as error:
            self.image_label.setText(f"Não foi possível carregar a imagem: {error}")
            self._set_controls()
            return
        self._current_is_original = False
        self._current_data = self._optimized_data
        self._fit_mode = True
        self._zoom = 1.0
        self.title.setText(item["title"])
        self.details.setText(self._details(item))
        self.image_label.setPixmap(QPixmap())
        self.image_label.setText("Carregando imagem...")
        self._set_controls()
        self._decode(self._current_data, generation)

    @staticmethod
    def _details(item):
        metadata = item["metadata"]
        format_name = metadata.get("image_format", "Desconhecido")
        width = metadata.get("image_width", "?")
        height = metadata.get("image_height", "?")
        original_size = int(metadata.get("image_original_size", metadata.get("source_size", "0")) or 0)
        optimized_size = int(metadata.get("image_optimized_size", metadata.get("image_size", "0")) or 0)
        imported = metadata.get("gallery_imported_at", "")
        modified = metadata.get("gallery_source_modified_at", "")
        return (
            f"{format_name} · {width} × {height} · "
            f"original: {ImageViewerDialog._format_size(original_size)} · "
            f"otimizada: {ImageViewerDialog._format_size(optimized_size)} · "
            f"importada: {imported or 'desconhecida'} · "
            f"modificada: {modified or 'desconhecida'}"
        )

    @staticmethod
    def _format_size(size):
        if size < 1024:
            return f"{size} B"
        if size < 1024 * 1024:
            return f"{size / 1024:.1f} KiB"
        return f"{size / (1024 * 1024):.1f} MiB"

    def _decode(self, data, generation):
        maximum_size = self._target_size()
        task = _DecodeImageTask(str(generation), data, maximum_size)
        self._active_task = task
        task.signals.complete.connect(self._decoded)
        self._pool.start(task)

    def _target_size(self):
        viewport = self.scroll_area.viewport().size()
        scale = 1.0 if self._fit_mode else self._zoom
        width = max(320, int(viewport.width() * scale))
        height = max(240, int(viewport.height() * scale))
        return (min(width, 4096), min(height, 4096))

    def _decoded(self, token, image, error):
        self._active_task = None
        if self.manager.is_database_locked() or int(token) != self._generation:
            return
        if error:
            self.image_label.setPixmap(QPixmap())
            self.image_label.setText(f"Imagem indisponível: {error}")
            return
        self.image_label.setText("")
        self.image_label.setPixmap(QPixmap.fromImage(image))
        self.image_label.resize(image.size())

    def _toggle_version(self):
        if self._current_data is None:
            return
        original_exists, _filename = self._available_versions()
        if not original_exists:
            return
        self._current_is_original = not self._current_is_original
        self._current_data = (
            self._original_data if self._current_is_original else self._optimized_data
        )
        self.version_button.setText(
            "Ver otimizada" if self._current_is_original else "Ver original"
        )
        self._generation += 1
        self._decode(self._current_data, self._generation)

    def _set_controls(self):
        self.previous_button.setEnabled(len(self.images) > 1 and self.index > 0)
        self.next_button.setEnabled(len(self.images) > 1 and self.index < len(self.images) - 1)
        has_original, _filename = self._available_versions()
        self.version_button.setEnabled(has_original and self._current_data is not None)
        self.version_button.setText(
            "Ver otimizada" if self._current_is_original else "Ver original"
        )

    def _navigate(self, offset):
        new_index = self.index + offset
        if 0 <= new_index < len(self.images) and not self.manager.is_database_locked():
            self.index = new_index
            self._load_current()

    def _change_zoom(self, multiplier):
        self._fit_mode = False
        self._zoom = min(4.0, max(0.25, self._zoom * multiplier))
        if self._current_data is not None:
            self._generation += 1
            self._decode(self._current_data, self._generation)

    def _fit(self):
        self._fit_mode = True
        self._zoom = 1.0
        if self._current_data is not None:
            self._generation += 1
            self._decode(self._current_data, self._generation)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._fit_mode and self._current_data is not None:
            self._generation += 1
            self._decode(self._current_data, self._generation)

    def clear_sensitive_data(self, reject=True):
        self._generation += 1
        self._active_task = None
        self._current_data = None
        self._original_data = None
        self._optimized_data = None
        self.images.clear()
        self.image_label.setPixmap(QPixmap())
        self.image_label.clear()
        self.details.clear()
        self.title.clear()
        if reject:
            self.reject()

    def closeEvent(self, event):
        self._pool.clear()
        self._pool.waitForDone(1000)
        self.clear_sensitive_data(reject=False)
        super().closeEvent(event)
