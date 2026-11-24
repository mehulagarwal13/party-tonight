import io

from PIL import Image


def png(size: tuple[int, int] = (800, 600), fmt: str = "PNG", exif: bool = False) -> bytes:
    img = Image.new("RGB", size, (200, 120, 40))
    out = io.BytesIO()
    if exif:
        e = Image.Exif()
        e[0x010F] = "SecretCamera"  # camera make; GPS lives in the same block
        img.save(out, fmt, exif=e)
    else:
        img.save(out, fmt)
    return out.getvalue()
