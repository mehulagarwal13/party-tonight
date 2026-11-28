import asyncio
import io

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.errors import ApiError

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
_ALLOWED = {"JPEG", "PNG", "WEBP"}
Image.MAX_IMAGE_PIXELS = 40_000_000  # Pillow only warns here; we enforce MAX_PIXELS ourselves
MAX_PIXELS = 16_000_000  # a 4000x4000 photo; checked from the header, before any decoding
_slots = asyncio.Semaphore(2)  # at most two images are decoded at the same time


def _process(data: bytes, max_side: int) -> bytes:
    try:
        opened = Image.open(io.BytesIO(data))
        if opened.format not in _ALLOWED:  # judged by content, never by file name
            raise ApiError(415, "bad_image_type", "Upload a JPEG, PNG or WebP image.")
        if opened.width * opened.height > MAX_PIXELS:
            raise ApiError(413, "image_too_large", "That image is too large. Use a smaller photo.")
        img = ImageOps.exif_transpose(opened).convert("RGB")
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
        raise ApiError(415, "bad_image_type", "That file is not a usable image.") from exc
    img.thumbnail((max_side, max_side))
    out = io.BytesIO()
    img.save(out, "WEBP", quality=82)  # re-encoding drops EXIF, including GPS
    return out.getvalue()


async def clean_image(data: bytes, *, max_side: int) -> bytes:
    """Validate by content, fix orientation, shrink and re-encode as WebP without metadata."""
    if len(data) > MAX_UPLOAD_BYTES:
        raise ApiError(413, "image_too_large", "Images can be at most 5 MB.")
    async with _slots:
        return await asyncio.to_thread(_process, data, max_side)
