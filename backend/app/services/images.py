"""Image pipeline: verify, fix orientation, strip location data, generate thumbnails.

The browser already resizes to ~2560 px and re-encodes (which drops EXIF), so most
uploads are stored byte-for-byte. Anything still carrying a rotation tag, GPS data,
or oversized dimensions is re-encoded once.
"""

import io
import warnings
from dataclasses import dataclass

from PIL import Image, ImageOps

FORMATS = {"JPEG": ("image/jpeg", "jpg"), "PNG": ("image/png", "png"), "WEBP": ("image/webp", "webp")}
THUMB_EDGE = 400
MEDIUM_EDGE = 1200
ORIENTATION_TAG = 0x0112
GPS_IFD_TAG = 0x8825

# Decompression-bomb protection: refuse absurd pixel counts outright.
Image.MAX_IMAGE_PIXELS = 60_000_000
warnings.simplefilter("error", Image.DecompressionBombWarning)


class ImageRejected(Exception):
    def __init__(self, code: str, message: str, status: int) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


@dataclass
class ProcessedImage:
    original: bytes
    content_type: str
    ext: str
    width: int
    height: int
    thumb: bytes  # WebP
    medium: bytes  # WebP


def _webp(img: Image.Image, edge: int) -> bytes:
    copy = img.copy()
    copy.thumbnail((edge, edge), Image.Resampling.LANCZOS)
    if copy.mode not in ("RGB", "RGBA"):
        copy = copy.convert("RGBA" if "A" in copy.getbands() or copy.mode == "P" else "RGB")
    buf = io.BytesIO()
    copy.save(buf, "WEBP", quality=80, method=4)
    return buf.getvalue()


def _encode(img: Image.Image, fmt: str) -> bytes:
    buf = io.BytesIO()
    if fmt == "JPEG":
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        img.save(buf, "JPEG", quality=92, optimize=True)
    elif fmt == "PNG":
        img.save(buf, "PNG", optimize=True)
    else:
        img.save(buf, "WEBP", quality=90)
    return buf.getvalue()  # no exif= argument: metadata is dropped


def process_image(data: bytes, max_edge: int | None = None) -> ProcessedImage:
    try:
        with Image.open(io.BytesIO(data)) as probe:
            fmt = probe.format
            probe.verify()
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ImageRejected("image_too_large", "Image dimensions are too large", 413)
    except Exception:
        raise ImageRejected("invalid_image", "The file is not a readable image", 422)

    if fmt not in FORMATS:
        raise ImageRejected("unsupported_type", "Only JPEG, PNG and WebP images are supported", 415)

    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ImageRejected("image_too_large", "Image dimensions are too large", 413)
    except Exception:
        raise ImageRejected("invalid_image", "The file is not a readable image", 422)

    exif = img.getexif()
    rotated = exif.get(ORIENTATION_TAG, 1) not in (1, None)
    has_gps = GPS_IFD_TAG in exif
    oriented = ImageOps.exif_transpose(img) or img
    oversized = bool(max_edge) and max(oriented.size) > max_edge  # type: ignore[operator]

    if rotated or has_gps or oversized:
        work = oriented.copy()
        if oversized:
            work.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)  # type: ignore[arg-type]
        original = _encode(work, fmt)
        width, height = work.size
        base = work
    else:
        original = data
        width, height = oriented.size
        base = oriented

    content_type, ext = FORMATS[fmt]
    return ProcessedImage(
        original=original,
        content_type=content_type,
        ext=ext,
        width=width,
        height=height,
        thumb=_webp(base, THUMB_EDGE),
        medium=_webp(base, MEDIUM_EDGE),
    )


def derivative_keys(original_key: str) -> list[str]:
    """pins/a/b/original.jpg -> [original, thumb.webp, medium.webp]"""
    folder = original_key.rsplit("/", 1)[0]
    return [original_key, f"{folder}/thumb.webp", f"{folder}/medium.webp"]
