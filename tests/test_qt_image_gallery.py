import io
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PIL import Image
from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog, QMessageBox
from pykeepass import PyKeePass, create_database

from core.keepass_manager import KeePassManager
from ui.qt.image_gallery_page import ImageGalleryPage
from ui.qt.image_viewer import ImageViewerDialog
from utils.image_processing import compress_lossy_jpeg, inspect_image


PASSWORD = "Disposable-Qt-Image-Password"


class _Config:
    @staticmethod
    def get(key, default=None):
        return False if key == "auto_backup" else default


@pytest.fixture(scope="module")
def application():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture(autouse=True)
def cleanup_created_qt_widgets(application):
    existing = set(application.topLevelWidgets())
    yield
    for widget in set(application.topLevelWidgets()) - existing:
        widget.close()
        widget.deleteLater()
    application.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    application.processEvents()


def _disposable_manager(directory):
    directory.mkdir(parents=True, exist_ok=True)
    database_path = directory / "synthetic.kdbx"
    create_database(str(database_path), password=PASSWORD)
    key_path = directory / ".hmac_key"
    key_path.write_bytes(b"synthetic-hmac-key-material-32bytes")
    manager = object.__new__(KeePassManager)
    manager.pasta_cofre = str(directory)
    manager.db_path = str(database_path)
    manager.hmac_key_path = str(key_path)
    manager.db = PyKeePass(str(database_path), password=PASSWORD)
    manager.master_password = PASSWORD
    manager._initialized = True
    manager._pending_save = False
    manager._auto_backup_in_progress = False
    manager.on_database_opened = None
    manager.config_manager = _Config()
    manager.credential_provider = lambda: PASSWORD
    manager.session_closer = lambda: None
    manager.notification_handler = lambda *_args: None
    return manager


def _png():
    output = io.BytesIO()
    Image.new("RGB", (160, 100), color=(18, 92, 176)).save(output, format="PNG")
    return output.getvalue()


def _store_image(manager, name="Synthetic photo", folder="Tests/Photos"):
    original = _png()
    optimized, _details = compress_lossy_jpeg(original, 70)
    metadata = {
        "gallery_folder": folder,
        "image_category": "Synthetic",
        "image_format": "JPEG",
        "image_width": "160",
        "image_height": "100",
        "image_size": str(len(optimized)),
        "image_optimized_size": str(len(optimized)),
        "image_original_size": str(len(original)),
        "image_sha256": "synthetic-hash",
        "gallery_original_sha256": "synthetic-original-hash",
        "gallery_imported_at": "2026-03-04T05:06:07-03:00",
    }
    entry = manager.add_gallery_image(
        name, f"{name.lower().replace(' ', '-')}.png", optimized, metadata, original
    )
    return entry, original, optimized


def test_qt_gallery_loads_thumbnails_and_hides_everything_when_locked(
    application, tmp_path
):
    manager = _disposable_manager(tmp_path)
    _store_image(manager)
    page = ImageGalleryPage(manager)
    page.show()
    page.refresh()
    for _attempt in range(50):
        if not page._thumbnail_queue and not page._thumbnail_tasks:
            break
        QTest.qWait(20)

    assert page.thumbnails.count() == 1
    assert not page.thumbnails.item(0).icon().isNull()
    assert page.details_table.rowCount() == 1

    manager.close_database()
    page.refresh()

    assert page.thumbnails.count() == 0
    assert page.details_table.rowCount() == 0
    assert page.images == []
    assert not page.import_button.isEnabled()
    assert "Cofre bloqueado" in page.state_label.text()
    assert page.folder_filter.count() == 1
    assert page.category_filter.count() == 1


def test_qt_import_runs_in_background_and_stores_without_plaintext_files(
    application, tmp_path, monkeypatch
):
    vault_dir = tmp_path / "vault"
    source_dir = tmp_path / "selected-file"
    source_dir.mkdir()
    source_path = source_dir / "synthetic-source.png"
    source_path.write_bytes(_png())
    manager = _disposable_manager(vault_dir)
    page = ImageGalleryPage(manager)
    preview_values = {}

    class _ImportPreview:
        def __init__(
            self,
            path,
            original,
            candidate,
            metadata,
            _previews,
            _mode,
            _quality,
            _parent,
        ):
            preview_values.update(
                path=path,
                original=original,
                candidate=candidate,
                metadata=metadata,
            )

        def exec(self):
            return 1

        def values(self):
            return {
                "title": "Synthetic import",
                "optimized": preview_values["candidate"],
                "original": (
                    preview_values["original"]
                    if preview_values["candidate"] != preview_values["original"]
                    else None
                ),
                "metadata": preview_values["metadata"],
            }

        def clear_sensitive_data(self, reject=True):
            return None

    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileNames",
        lambda *_args, **_kwargs: ([str(source_path)], ""),
    )
    monkeypatch.setattr(
        QInputDialog, "getText", lambda *_args, **_kwargs: ("Synthetic", True)
    )
    monkeypatch.setattr(
        "ui.qt.image_gallery_page._ImportPreviewDialog", _ImportPreview
    )
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda *_args, **_kwargs: QMessageBox.StandardButton.No,
    )

    page.import_images("lossless")
    for _attempt in range(100):
        if not page.progress.isVisible() and manager.get_gallery_images():
            break
        QTest.qWait(25)

    images = manager.get_gallery_images()
    assert len(images) == 1
    record = images[0]
    assert record["title"] == "Synthetic import"
    optimized_filename = record["metadata"]["gallery_optimized_filename"]
    optimized = manager.read_gallery_image(record["entry"], optimized_filename)
    assert inspect_image(optimized)["format"] == "PNG"
    assert manager._verify_database_integrity()
    assert not any(
        filename.endswith((".png", ".jpg", ".jpeg", ".webp"))
        for filename in os.listdir(vault_dir)
    )
    assert source_path.exists()


def test_viewer_supports_original_optimized_toggle_and_navigation(
    application, tmp_path
):
    manager = _disposable_manager(tmp_path)
    first, original, optimized = _store_image(manager, "First image", "Tests")
    second, _other_original, _other_optimized = _store_image(
        manager, "Second image", "Tests"
    )
    images = manager.get_gallery_images()
    viewer = ImageViewerDialog(manager, images, 0)
    for _attempt in range(50):
        if not viewer.image_label.pixmap().isNull():
            break
        QTest.qWait(20)

    assert not viewer.image_label.pixmap().isNull()
    assert viewer.version_button.isEnabled()
    viewer._toggle_version()
    for _attempt in range(50):
        if not viewer.image_label.pixmap().isNull():
            break
        QTest.qWait(20)
    assert viewer._current_data == original
    viewer._navigate(1)
    assert viewer.index == 1
    assert viewer._current_data == manager.read_gallery_image(
        second, second.custom_properties["gallery_optimized_filename"]
    )
    assert optimized


def test_viewer_zoom_is_immediate_fit_resets_and_mouse_wheel_zoom_works(
    application, tmp_path
):
    manager = _disposable_manager(tmp_path)
    _store_image(manager)
    viewer = ImageViewerDialog(manager, manager.get_gallery_images())
    viewer.show()
    for _attempt in range(50):
        if not viewer._source_image.isNull():
            break
        QTest.qWait(20)

    fitted_size = viewer.image_label.size()
    viewer.zoom_in_button.click()
    zoomed_size = viewer.image_label.size()
    assert zoomed_size.width() > fitted_size.width()
    assert zoomed_size.height() > fitted_size.height()

    class _WheelEvent:
        @staticmethod
        def angleDelta():
            return QPoint(0, 120)

        @staticmethod
        def position():
            return QPoint(120, 100)

        @staticmethod
        def accept():
            return None

    viewer.scroll_area.wheelEvent(_WheelEvent())
    assert viewer.image_label.width() > zoomed_size.width()

    viewer.fit_button.click()
    assert viewer.image_label.size() == fitted_size
    viewer.close()


def test_viewer_version_toggle_reports_visible_original_and_optimized_states(
    application, tmp_path
):
    manager = _disposable_manager(tmp_path)
    _store_image(manager)
    viewer = ImageViewerDialog(manager, manager.get_gallery_images())
    for _attempt in range(50):
        if not viewer._source_image.isNull():
            break
        QTest.qWait(20)

    assert "versão exibida: otimizada" in viewer.details.text()
    viewer.version_button.click()
    for _attempt in range(50):
        if "versão exibida: original" in viewer.details.text():
            if not viewer._source_image.isNull():
                break
        QTest.qWait(20)

    assert viewer._current_is_original
    assert viewer.version_button.text() == "Ver otimizada"
    assert "versão exibida: original" in viewer.details.text()
    viewer.close()


def test_image_import_rejects_invalid_and_oversized_data():
    from utils.image_processing import MAX_IMAGE_BYTES, inspect_image

    with pytest.raises(ValueError):
        inspect_image(b"not an image")
    with pytest.raises(ValueError, match="50 MiB"):
        inspect_image(b"x" * (MAX_IMAGE_BYTES + 1))
