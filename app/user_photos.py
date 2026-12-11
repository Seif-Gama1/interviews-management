"""Per-user profile photos: pick, crop and store under assets/photos/users/."""
import hashlib
import re
from pathlib import Path

from PyQt6.QtCore import QRect, Qt
from PyQt6.QtGui import QImage, QImageReader
from PyQt6.QtWidgets import QFileDialog

PHOTO_DIR = Path("assets") / "photos" / "users"
PHOTO_SIZE = 256


def _safe_name(username: str) -> str:
    """Stable, filesystem-safe filename for a username (Arabic names get a short hash)."""
    name = re.sub(r"[^A-Za-z0-9_-]+", "_", username.strip().lower()).strip("_")
    return name or hashlib.sha1(username.encode("utf-8")).hexdigest()[:12]


def photo_dir(root: Path) -> Path:
    return Path(root) / PHOTO_DIR


def photo_path(root: Path, filename: str) -> Path | None:
    if not filename:
        return None
    path = photo_dir(root) / Path(filename).name
    return path if path.is_file() else None


def user_photo_path(root: Path, user: dict) -> Path | None:
    """Find the current user's photo; also accepts a manually dropped <username>.png."""
    path = photo_path(root, (user or {}).get("photo", ""))
    if path is not None:
        return path
    name = _safe_name((user or {}).get("username", ""))
    for ext in ("png", "jpg", "jpeg"):
        legacy = photo_dir(root) / f"{name}.{ext}"
        if legacy.is_file():
            return legacy
    return None


def choose_photo(parent=None) -> str | None:
    path, _ = QFileDialog.getOpenFileName(parent, "اختيار صورة المستخدم", "",
                                          "الصور (*.png *.jpg *.jpeg *.bmp);;كل الملفات (*)")
    return path or None


def save_photo(root: Path, username: str, source: str | Path) -> str:
    """Crop the source image to a centred square, save as PNG, return the stored filename."""
    reader = QImageReader(str(source))
    reader.setAutoTransform(True)                 # apply EXIF orientation before cropping
    image = reader.read()
    if image.isNull():
        raise ValueError("تعذر قراءة الصورة — اختر ملف صورة صالحاً")
    
    width = image.width()
    height = image.height()

    # Slightly smaller than the shortest dimension,
    # allowing horizontal and vertical adjustments.
    side = int(min(width, height) * 0.98)

    # Adjust these to reposition the crop.
    center_x = 0.45
    center_y = 0.50

    x = round(width * center_x - side / 2)
    y = round(height * center_y - side / 2)

    # Keep crop inside image boundaries.
    x = max(0, min(x, width - side))
    y = max(0, min(y, height - side))

    image = image.copy(QRect(x, y, side, side))

    image = image.scaled(PHOTO_SIZE, PHOTO_SIZE, Qt.AspectRatioMode.IgnoreAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
    folder = photo_dir(root)
    folder.mkdir(parents=True, exist_ok=True)
    filename = f"{_safe_name(username)}.png"
    if not image.save(str(folder / filename), "PNG"):
        raise ValueError("تعذر حفظ الصورة")
    return filename


def choose_and_save_photo(root: Path, username: str, parent=None) -> str | None:
    source = choose_photo(parent)
    return save_photo(root, username, source) if source else None
