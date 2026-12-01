import io

from PIL import Image
from pykeepass import PyKeePass, create_database

from core.keepass_manager import KeePassManager


class _Config:
    @staticmethod
    def get(key, default=None):
        return False if key == "auto_backup" else default


def _temporary_manager(tmp_path):
    database_path = tmp_path / "synthetic.kdbx"
    password = "Synthetic-Test-Only-Password"
    create_database(str(database_path), password=password)
    key_path = tmp_path / ".hmac_key"
    key_path.write_bytes(b"synthetic-hmac-key-material-32bytes")

    manager = object.__new__(KeePassManager)
    manager.pasta_cofre = str(tmp_path)
    manager.db_path = str(database_path)
    manager.hmac_key_path = str(key_path)
    manager.db = PyKeePass(str(database_path), password=password)
    manager.master_password = password
    manager._initialized = True
    manager._pending_save = False
    manager._auto_backup_in_progress = False
    manager.on_database_opened = None
    manager.config_manager = _Config()
    return manager, database_path, password


def _synthetic_png():
    output = io.BytesIO()
    Image.new("RGB", (12, 9), color=(9, 80, 140)).save(output, format="PNG")
    return output.getvalue()


def test_contact_and_image_round_trip_inside_disposable_keepass(tmp_path):
    manager, database_path, password = _temporary_manager(tmp_path)
    contact_fields = {
        "forticore_kind": "contact",
        "contact_id": "synthetic-contact-id",
        "name": "Synthetic Person",
        "phone": "+1 555 0102",
    }

    assert manager.add_entry(
        title="Contato",
        custom_properties=contact_fields,
        protected_properties=["name", "phone"],
        group_name="FortiCore Contatos",
    )
    image_data = _synthetic_png()
    assert manager.create_gallery_folder("Synthetic/Folder")
    image_entry = manager.add_gallery_image(
        "Synthetic image",
        "synthetic.png",
        image_data,
        {
            "gallery_folder": "Synthetic/Folder",
            "image_format": "PNG",
            "image_width": "12",
            "image_height": "9",
            "image_size": str(len(image_data)),
        },
    )
    assert image_entry is not None
    assert manager._verify_database_integrity()

    reopened = PyKeePass(str(database_path), password=password)
    reopened_contact = next(
        entry
        for entry in reopened.entries
        if (entry.custom_properties or {}).get("forticore_kind") == "contact"
    )
    assert reopened_contact.is_custom_property_protected("phone")
    assert reopened_contact.custom_properties["phone"] == "+1 555 0102"
    reopened_image = next(
        entry
        for entry in reopened.entries
        if (entry.custom_properties or {}).get("forticore_kind") == "image"
    )
    assert reopened_image.attachments[0].binary == image_data
    assert reopened.find_groups(name="Folder", first=True) is not None

    assert manager.get_all_entries() == []
    assert manager.delete_contact(manager.get_contact_entries()[0]["entry"])
    assert manager.delete_gallery_image(manager.get_gallery_images()[0]["entry"])
    assert manager._verify_database_integrity()
    reopened_after_delete = PyKeePass(str(database_path), password=password)
    assert not any(
        (entry.custom_properties or {}).get("forticore_kind") in {"contact", "image"}
        for entry in reopened_after_delete.entries
    )
