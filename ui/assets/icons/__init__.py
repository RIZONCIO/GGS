"""Icon helpers for Phosphor icons and the FortiCore Sentinel mascot icon."""

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap
import qtawesome as qta


APP_ICON_FILENAME = "Mascote-Urso-logo.ico"
LEGACY_ICON_FILENAME = "logo.ico"
_APP_ICON_SIZES = (16, 20, 24, 32, 48, 64, 128, 256)


def phosphor_icon(name: str, color: str):
    return qta.icon(f"ph.{name}", color=color)


def get_app_icon_path(base_dir: Optional[Path] = None) -> Optional[Path]:
    """Resolves the official mascot ICO path with fallback to legacy logo.ico."""
    root = Path(base_dir) if base_dir is not None else Path(__file__).resolve().parents[3]
    img_dir = root / "img"
    for candidate in (APP_ICON_FILENAME, LEGACY_ICON_FILENAME):
        path = img_dir / candidate
        if path.is_file():
            return path
    return None


def load_app_icon(base_dir: Optional[Path] = None) -> QIcon:
    """Loads the official application QIcon populated across standard resolutions."""
    path = get_app_icon_path(base_dir=base_dir)
    if path is None:
        return QIcon()
    base_icon = QIcon(str(path))
    if base_icon.isNull():
        return base_icon

    # Populate smooth-scaled pixmaps across common Windows/DPI icon sizes
    # when the ICO embeds a single high-res (256x256) surface.
    source_pixmap = base_icon.pixmap(256, 256)
    if source_pixmap.isNull():
        return base_icon

    multi_res_icon = QIcon()
    existing = {(s.width(), s.height()) for s in base_icon.availableSizes()}
    for size in _APP_ICON_SIZES:
        if (size, size) in existing:
            multi_res_icon.addPixmap(base_icon.pixmap(size, size))
        else:
            scaled = source_pixmap.scaled(
                size,
                size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            multi_res_icon.addPixmap(scaled)
    return multi_res_icon
