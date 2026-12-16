"""Sanitização de imagens enviadas por usuários.

Toda imagem recebida é decodificada e regravada em WebP: descarta EXIF (GPS,
dispositivo), neutraliza polyglots (bytes extras após a imagem) e normaliza o
nome do arquivo. O tamanho em pixels é checado pelo cabeçalho antes de
decodificar, contra decompression bombs.
"""
import io
from uuid import uuid4

from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_PIXELS = 4096 * 4096
MAX_OUTPUT_SIDE = 2048
ALLOWED_FORMATS = frozenset({"JPEG", "PNG", "WEBP"})
WEBP_QUALITY = 90


class InvalidImage(ValueError):
    pass


def _has_alpha(img: Image.Image) -> bool:
    return img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info)


def sanitize_image(data: bytes) -> bytes:
    """Valida e regrava a imagem como WebP sem metadados. Levanta InvalidImage."""
    if len(data) > MAX_UPLOAD_BYTES:
        raise InvalidImage(f"Imagem excede {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")
    try:
        with Image.open(io.BytesIO(data)) as img:
            if img.format not in ALLOWED_FORMATS:
                raise InvalidImage("Tipo de imagem inválido. Use JPEG, PNG ou WebP.")
            width, height = img.size
            if width * height > MAX_PIXELS:
                raise InvalidImage("Resolução da imagem muito alta.")
            img.load()
            oriented = ImageOps.exif_transpose(img)
            converted = oriented.convert("RGBA" if _has_alpha(oriented) else "RGB")
    except InvalidImage:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise InvalidImage("Arquivo não é uma imagem válida.")

    converted.thumbnail((MAX_OUTPUT_SIDE, MAX_OUTPUT_SIDE))
    out = io.BytesIO()
    converted.save(out, format="WEBP", quality=WEBP_QUALITY, method=4)
    return out.getvalue()


def sanitize_upload(file) -> ContentFile:
    """Sanitiza um UploadedFile e devolve um ContentFile com nome aleatório."""
    if file.size > MAX_UPLOAD_BYTES:
        raise InvalidImage(f"Imagem excede {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")
    return ContentFile(sanitize_image(file.read()), name=f"{uuid4().hex}.webp")
