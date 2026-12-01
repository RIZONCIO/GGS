"""Centralized mascot management for FortiCore Sentinel."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, Optional, Tuple, Union

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap


class MascotManager:
    """Manages loading, caching, scaling, and distribution of official mascots.

    Preserves original PNG quality, true transparency, and aspect ratios.
    """

    _instance: Optional["MascotManager"] = None

    # Canonical role identifiers
    PASSWORDS = "passwords"
    PHOTOS = "photos"
    CONTACTS = "contacts"
    PROFESSOR = "professor"

    # Mapping of page keys to canonical mascot keys
    PAGE_MASCOT_MAP = {
        "vault": PASSWORDS,
        "password": PASSWORDS,
        "images": PHOTOS,
        "contacts": CONTACTS,
        # security, settings, about intentionally have no mascot
        "security": None,
        "settings": None,
        "about": None,
    }

    # Possible filenames for each mascot in priority order
    MASCOT_FILENAMES = {
        PASSWORDS: (
            "passwords.png",
            "Urso mascote – variação Senhas e dados.png",
            "Urso mascote - variação Senhas e dados.png",
        ),
        PHOTOS: (
            "photos.png",
            "Urso mascote – variação Fotos.png",
            "Urso mascote – variação Fotos .png",
            "Urso mascote - variação Fotos.png",
        ),
        CONTACTS: (
            "contacts.png",
            "Urso mascote – variação Lista telefônica.png",
            "Urso mascote - variação Lista telefônica.png",
        ),
        PROFESSOR: (
            "professor.png",
            "Urso mascote – variação Professor (óculos).png",
            "Urso mascote - variação Professor (óculos).png",
        ),
    }

    def __init__(self, base_dir: Optional[Union[str, Path]] = None):
        if base_dir:
            self.base_dir = Path(base_dir).resolve()
        else:
            # Root directory is two levels up from ui/qt
            self.base_dir = Path(__file__).resolve().parents[2]

        self.search_dirs = [
            self.base_dir / "assets" / "mascots",
            self.base_dir / "img",
        ]

        self._pixmap_cache: Dict[Tuple[str, Optional[int], Optional[int]], QPixmap] = {}
        self._image_cache: Dict[str, QImage] = {}
        self._path_cache: Dict[str, Optional[Path]] = {}

    @classmethod
    def get_instance(cls, base_dir: Optional[Union[str, Path]] = None) -> "MascotManager":
        if cls._instance is None:
            cls._instance = cls(base_dir=base_dir)
        return cls._instance

    def _normalize_key(self, key_or_name: str) -> Optional[str]:
        if not key_or_name:
            return None
        cleaned = key_or_name.strip().lower()
        if cleaned in self.MASCOT_FILENAMES:
            return cleaned
        if cleaned in self.PAGE_MASCOT_MAP:
            return self.PAGE_MASCOT_MAP[cleaned]
        if "senha" in cleaned or "dado" in cleaned or "vault" in cleaned or "pass" in cleaned:
            return self.PASSWORDS
        if "foto" in cleaned or "mídia" in cleaned or "midia" in cleaned or "image" in cleaned or "photo" in cleaned:
            return self.PHOTOS
        if "lista" in cleaned or "telef" in cleaned or "contat" in cleaned or "contact" in cleaned or "phone" in cleaned:
            return self.CONTACTS
        if "prof" in cleaned or "óculo" in cleaned or "oculo" in cleaned or "tutor" in cleaned or "guide" in cleaned:
            return self.PROFESSOR
        return None

    def get_path(self, key_or_name: str) -> Optional[Path]:
        """Resolves the filesystem path for a given mascot key or name."""
        canonical_key = self._normalize_key(key_or_name)
        lookup_key = canonical_key or key_or_name.strip()

        if lookup_key in self._path_cache:
            return self._path_cache[lookup_key]

        candidates = []
        if canonical_key in self.MASCOT_FILENAMES:
            candidates.extend(self.MASCOT_FILENAMES[canonical_key])
        candidates.append(key_or_name.strip())

        for directory in self.search_dirs:
            if not directory.is_dir():
                continue
            for candidate in candidates:
                candidate_path = directory / candidate
                if candidate_path.is_file():
                    self._path_cache[lookup_key] = candidate_path
                    return candidate_path

        # If still not found, search directories for loose substring match
        for directory in self.search_dirs:
            if not directory.is_dir():
                continue
            for file_path in directory.iterdir():
                if file_path.suffix.lower() == ".png":
                    normalized_found = self._normalize_key(file_path.stem)
                    if normalized_found and normalized_found == canonical_key:
                        self._path_cache[lookup_key] = file_path
                        return file_path

        self._path_cache[lookup_key] = None
        return None

    def get_image(self, key_or_name: str) -> Optional[QImage]:
        """Loads and returns a QImage preserving transparent alpha channel."""
        canonical = self._normalize_key(key_or_name) or key_or_name
        if canonical in self._image_cache:
            return self._image_cache[canonical]

        file_path = self.get_path(key_or_name)
        if not file_path or not file_path.is_file():
            return None

        image = QImage(str(file_path))
        if image.isNull():
            return None

        # Convert to Premultiplied ARGB or ARGB to guarantee full 32-bit alpha fidelity
        if image.format() != QImage.Format.Format_ARGB32_Premultiplied:
            image = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)

        self._image_cache[canonical] = image
        return image

    def get_pixmap(
        self,
        key_or_name: str,
        width: Optional[int] = None,
        height: Optional[int] = None,
        keep_aspect_ratio: bool = True,
    ) -> Optional[QPixmap]:
        """Returns a cached QPixmap with smooth scaling and preserved aspect ratio."""
        canonical = self._normalize_key(key_or_name) or key_or_name
        cache_key = (str(canonical), width, height)
        if cache_key in self._pixmap_cache:
            return self._pixmap_cache[cache_key]

        base_image = self.get_image(key_or_name)
        if base_image is None or base_image.isNull():
            return None

        pixmap = QPixmap.fromImage(base_image)
        if pixmap.isNull():
            return None

        if width is not None or height is not None:
            target_w = width if width is not None else pixmap.width()
            target_h = height if height is not None else pixmap.height()
            aspect_mode = (
                Qt.AspectRatioMode.KeepAspectRatio
                if keep_aspect_ratio
                else Qt.AspectRatioMode.IgnoreAspectRatio
            )
            pixmap = pixmap.scaled(
                target_w,
                target_h,
                aspect_mode,
                Qt.TransformationMode.SmoothTransformation,
            )

        self._pixmap_cache[cache_key] = pixmap
        return pixmap

    def get_mascot_for_page(
        self,
        page_key: str,
        width: Optional[int] = None,
        height: Optional[int] = None,
    ) -> Optional[QPixmap]:
        """Returns the mascot pixmap designated for a specific page, or None if none."""
        canonical = self.PAGE_MASCOT_MAP.get(page_key.lower().strip())
        if not canonical:
            return None
        return self.get_pixmap(canonical, width=width, height=height)

    def get_tutorial_mascot(
        self,
        width: Optional[int] = None,
        height: Optional[int] = None,
    ) -> Optional[QPixmap]:
        """Returns Professor mascot (with glasses) for tutorials and general guidance."""
        return self.get_pixmap(self.PROFESSOR, width=width, height=height)

    def clear_cache(self):
        """Clears in-memory caches."""
        self._pixmap_cache.clear()
        self._image_cache.clear()
        self._path_cache.clear()
