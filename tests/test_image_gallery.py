import io
import random

from PIL import Image
from pykeepass import PyKeePass, create_database

from core.keepass_manager import KeePassManager
from utils.image_processing import compress_lossy_jpeg, inspect_image


PASSWORD = "Disposable-Image-Warehouse-Password"


class _Config:
    @staticmethod
    def get(key, default=None):
        return False if key == "auto_backup" else default


def _disposable_manager(directory):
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


def _synthetic_png():
    random_source = random.Random(42)
    pixels = bytes(random_source.randrange(256) for _ in range(256 * 256 * 3))
    output = io.BytesIO()
    Image.frombytes("RGB", (256, 256), pixels).save(output, format="PNG")
    return output.getvalue()


def _metadata(folder="Synthetic/Photos"):
    return {
        "gallery_folder": folder,
        "image_category": "Fictícios",
        "image_format": "JPEG",
        "image_width": "256",
        "image_height": "256",
        "image_size": "20",
        "image_sha256": "synthetic-optimized-hash",
        "gallery_original_sha256": "synthetic-original-hash",
        "gallery_imported_at": "2026-01-02T03:04:05-03:00",
    }


def test_image_versions_metadata_and_folders_are_protected_inside_kdbx(tmp_path):
    manager = _disposable_manager(tmp_path)
    original = _synthetic_png()
    optimized, _details = compress_lossy_jpeg(original, 55)
    assert len(optimized) < len(original)
    metadata = _metadata()
    metadata["image_original_size"] = str(len(original))
    metadata["image_optimized_size"] = str(len(optimized))

    assert manager.create_gallery_folder("Synthetic/Photos/Events")
    entry = manager.add_gallery_image(
        "Synthetic image",
        "synthetic.png",
        optimized,
        metadata,
        original_data=original,
    )
    assert entry is not None
    images = manager.get_gallery_images()

    assert len(images) == 1
    image = images[0]
    original_filename = entry.custom_properties["gallery_original_filename"]
    assert manager.read_gallery_image(entry, "synthetic.png") == optimized
    assert manager.read_gallery_image(entry, original_filename) == original
    assert entry.group.name == "Photos"
    assert image["folder"] == "Synthetic/Photos"
    for key in ("image_category", "image_sha256", "gallery_original_sha256"):
        assert entry.is_custom_property_protected(key)
    for attachment in entry.attachments:
        assert manager.db.payload.inner_header.binary[attachment.id].data[0] == 1
    assert manager._verify_database_integrity()

    names = {path.name for path in tmp_path.iterdir()}
    assert "synthetic.png" not in names
    assert not any(name.endswith((".png", ".jpg", ".jpeg", ".webp")) for name in names)


def test_legacy_single_attachment_is_listed_as_one_image_and_can_be_moved(
    tmp_path,
):
    manager = _disposable_manager(tmp_path)
    data = _synthetic_png()
    metadata = _metadata(folder="")
    metadata.pop("gallery_original_sha256")
    entry = manager.add_gallery_image("Legacy image", "legacy.png", data, metadata)
    assert entry is not None

    images = manager.get_gallery_images()
    assert len(images) == 1
    assert images[0]["filename"] == "legacy.png"
    assert images[0]["metadata"].get("gallery_original_filename", "") == ""

    assert manager.create_gallery_folder("Synthetic/Archive")
    assert manager.update_gallery_image(
        entry,
        title="Renamed image",
        folder="Synthetic/Archive",
        metadata={"image_category": "Arquivo"},
    )
    updated = manager.get_gallery_images()[0]
    assert updated["title"] == "Renamed image"
    assert updated["folder"] == "Synthetic/Archive"
    assert updated["metadata"]["image_category"] == "Arquivo"
    assert entry.is_custom_property_protected("image_category")


def test_gallery_paths_reject_empty_and_parent_segments(tmp_path):
    manager = _disposable_manager(tmp_path)

    for invalid in ("", "Photos/", "../Photos", "Photos//Events"):
        try:
            manager.create_gallery_folder(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Invalid folder path was accepted: {invalid!r}")


def test_image_bytes_survive_verified_backup_restore_and_delete(tmp_path):
    manager = _disposable_manager(tmp_path)
    original = _synthetic_png()
    optimized, _details = compress_lossy_jpeg(original, 60)
    metadata = _metadata()
    metadata["image_original_size"] = str(len(original))
    metadata["image_optimized_size"] = str(len(optimized))
    entry = manager.add_gallery_image(
        "Backup image",
        "backup.png",
        optimized,
        metadata,
        original_data=original,
    )
    assert entry is not None
    original_filename = entry.custom_properties["gallery_original_filename"]
    backup_path = str(tmp_path / "synthetic-backup.kdbx")
    assert manager.backup_database(backup_path)

    assert manager.delete_gallery_image(entry)
    assert manager.get_gallery_images() == []
    assert manager.restore_database(backup_path)
    assert manager.open_database()
    restored = manager.get_gallery_images()
    assert len(restored) == 1
    assert manager.read_gallery_image(restored[0]["entry"], "backup.png") == optimized
    assert (
        manager.read_gallery_image(restored[0]["entry"], original_filename) == original
    )
    assert inspect_image(manager.read_gallery_image(restored[0]["entry"], "backup.png"))[
        "format"
    ] == "JPEG"
    assert manager._verify_database_integrity()

    assert manager.delete_gallery_image(restored[0]["entry"])
    assert manager.get_gallery_images() == []
