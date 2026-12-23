# Everything about the uploaded photos: checking what they really are, keeping
# them under photos/ with a random name, and making upright JPEG copies for the page.

import io
import os
import threading
import uuid
from dataclasses import dataclass

import pillow_heif
from PIL import Image, ImageOps, UnidentifiedImageError

from .config import get_settings

pillow_heif.register_heif_opener()  # Lets Pillow open iPhone HEIC photos.

settings = get_settings()
PHOTOS_DIR = os.path.join(settings.data_dir, "photos")
MAX_UPLOAD_BYTES = 15 * 1024 * 1024

# What Pillow calls each format we accept -> the extension we save it under.
# MPO is how Pillow names the JPEGs some phones make.
_IMAGE_EXTENSIONS = {"JPEG": ".jpg", "MPO": ".jpg", "PNG": ".png", "WEBP": ".webp", "HEIF": ".heic"}
MEDIA_TYPES = {".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".heic": "image/heic"}


class FileRejected(Exception):
    """The file can't be used. The message is shown to the person."""


@dataclass
class CheckedFile:
    extension: str


def check_file(data: bytes) -> CheckedFile:
    """Look at the content, not the file's name: a name can say anything."""
    if not data:
        raise FileRejected("This file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise FileRejected("This file is too big (15 MB maximum).")
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.verify()
            image_format = image.format
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise FileRejected("This file isn't an image.") from None
    if image_format not in _IMAGE_EXTENSIONS:
        raise FileRejected("This file isn't an image.")
    return CheckedFile(_IMAGE_EXTENSIONS[image_format])


def image_size(data: bytes) -> tuple[int, int]:
    """Width and height as the person sees the photo (a sideways phone photo is swapped)."""
    try:
        return _opened_upright(data).size
    except (OSError, ValueError, Image.DecompressionBombError):
        raise FileRejected("This image is damaged and can't be read.") from None


def _opened_upright(data: bytes) -> Image.Image:
    # Phones save photos sideways and note the rotation in the file: apply it.
    image = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
    if image.mode in ("RGBA", "LA", "P"):
        image = image.convert("RGBA")
        background = Image.new("RGB", image.size, "white")
        background.paste(image, mask=image.getchannel("A"))
        return background
    return image.convert("RGB")


def save_file(data: bytes, extension: str) -> str:
    """Keeps the original under a random name, and answers that name."""
    os.makedirs(PHOTOS_DIR, exist_ok=True)
    name = uuid.uuid4().hex + extension
    with open(os.path.join(PHOTOS_DIR, name), "wb") as f:
        f.write(data)
    return name


def file_path(name: str) -> str:
    return os.path.join(PHOTOS_DIR, name)


def _derived_names(name: str) -> list[str]:
    stem = os.path.splitext(name)[0]
    return [stem + ".jpg", stem + ".small.jpg"]  # the full-size and the 480 px JPEG copies


def delete_file(name: str | None) -> None:
    """Removes the original and the JPEG copies made from it."""
    if name:
        for each in (name, *_derived_names(name)):
            try:
                os.remove(file_path(each))
            except FileNotFoundError:
                pass


def as_jpeg(name: str, max_side: int | None = None) -> bytes:
    """Most browsers can't show HEIC, so the page gets a JPEG copy (shrunk to max_side
    for thumbnails); the original stays as it is."""
    with open(file_path(name), "rb") as f:
        image = _opened_upright(f.read())
    if max_side:
        image.thumbnail((max_side, max_side))
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=85)
    return out.getvalue()


# Opening a 48-megapixel photo takes about 400 MB, and a page of new photos asks for all of them at
# once: the copies are made one at a time.
_making_a_copy = threading.Lock()


def jpeg_copy_path(name: str, max_side: int | None = None) -> str:
    """Path of the JPEG copy of a photo, made the first time it's asked for and kept
    next to the original (<name>.jpg, or <name>.small.jpg when shrunk)."""
    full, small = _derived_names(name)
    path = file_path(small if max_side else full)
    if not os.path.exists(path):
        with _making_a_copy:
            if os.path.exists(path):  # another request made it while this one waited
                return path
            data = as_jpeg(name, max_side)
            # Written under another name, then moved: a request meanwhile never sees half a file.
            temp = f"{path}.{uuid.uuid4().hex}.tmp"
            with open(temp, "wb") as f:
                f.write(data)
            os.replace(temp, path)
    return path
