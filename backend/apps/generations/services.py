import base64
import binascii
from datetime import datetime

import requests
from django.conf import settings
from django.utils.dateparse import parse_datetime

from apps.common.images import MAX_UPLOAD_BYTES, InvalidImage, sanitize_image
from apps.products.models import Product
from apps.products.services import fetch_off_image

NEGATIVE_PROMPT = (
    "blurry, low quality, distorted text, misspelled text, watermark, "
    "deformed, jpeg artifacts, extra limbs"
)
IMG2IMG_STRENGTH = "0.55"
STABILITY_TIMEOUT = 120

# Stability only accepts a fixed set of aspect ratios (no arbitrary pixel sizes).
STABILITY_ASPECT_RATIOS = ["21:9", "16:9", "3:2", "5:4", "1:1", "4:5", "2:3", "9:16", "9:21"]


class StabilityError(Exception):
    def __init__(self, message: str, status: int):
        super().__init__(message)
        self.status = status


def decode_data_url_image(data_url: str) -> bytes:
    """Decodifica um data URL base64 e devolve a imagem sanitizada (WebP, sem EXIF)."""
    if not isinstance(data_url, str) or "," not in data_url:
        raise ValueError("Formato de data URL inválido.")
    encoded = data_url.split(",", 1)[1]
    # base64 infla 4/3; rejeita antes de alocar o decode.
    if len(encoded) > MAX_UPLOAD_BYTES * 4 // 3 + 4:
        raise ValueError(f"Imagem excede {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")
    try:
        data = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("Falha ao decodificar base64.")
    return sanitize_image(data)


def parse_cursor(raw: str | None) -> tuple[datetime, int] | None:
    """Cursor opaco "<createdAt ISO>|<id>". Desempate por id evita pular itens com o mesmo created_at."""
    if not raw or "|" not in raw:
        return None
    created_raw, id_raw = raw.rsplit("|", 1)
    try:
        created_at = parse_datetime(created_raw)
        pk = int(id_raw)
    except (TypeError, ValueError):
        return None
    if created_at is None:
        return None
    return created_at, pk


def resolve_base_image(user, *, data_url: str, product_id: int | None, off_image_url: str) -> bytes | None:
    """Foto do produto para image-to-image, sanitizada. Precedência: upload base64 >
    produto do catálogo do usuário > URL do Open Food Facts.

    Upload inválido levanta ValueError (erro do usuário). Foto de catálogo/OFF que
    falhar vira None: a geração segue em text-to-image, como antes.
    """
    if data_url:
        return decode_data_url_image(data_url)

    raw: bytes | None = None
    if product_id is not None:
        product = Product.objects.filter(user=user, pk=product_id).first()
        if product is None:
            raise ValueError("Produto não encontrado.")
        if product.image:
            with product.image.open("rb") as fh:
                raw = fh.read()
        elif product.off_image_url:
            raw = fetch_off_image(product.off_image_url)
    elif off_image_url:
        raw = fetch_off_image(off_image_url)

    if raw is None:
        return None
    try:
        return sanitize_image(raw)
    except InvalidImage:
        return None


def pick_aspect_ratio(width: int, height: int) -> str:
    target = width / height if height else 1.0
    best, best_diff = "1:1", float("inf")
    for ar in STABILITY_ASPECT_RATIOS:
        w, h = (int(x) for x in ar.split(":"))
        diff = abs(w / h - target)
        if diff < best_diff:
            best, best_diff = ar, diff
    return best


def generate(prompt: str, *, width: int, height: int, base_image: bytes | None = None) -> bytes:
    """Call Stability AI. text-to-image (core) or image-to-image (sd3.5). Returns webp bytes."""
    key = settings.STABILITY_KEY
    if not key:
        raise StabilityError("STABILITY_KEY não configurada no ambiente.", 500)

    is_img2img = base_image is not None
    sd3_model = settings.STABILITY_SD3_MODEL
    # endpoint path segment is "core" (cheapest t2i) or "sd3" (required for i2i)
    model = "sd3" if is_img2img else settings.STABILITY_MODEL
    endpoint = f"https://api.stability.ai/v2beta/stable-image/generate/{model}"

    # (None, value) tuples force multipart/form-data even without a file part.
    fields: dict = {
        "prompt": (None, prompt),
        "negative_prompt": (None, NEGATIVE_PROMPT),
        "output_format": (None, "webp"),
    }
    if is_img2img:
        fields["mode"] = (None, "image-to-image")
        fields["model"] = (None, sd3_model)
        fields["strength"] = (None, IMG2IMG_STRENGTH)
        fields["image"] = ("input.webp", base_image, "image/webp")
    else:
        # aspect_ratio and image are mutually exclusive on Stability.
        fields["aspect_ratio"] = (None, pick_aspect_ratio(width, height))
        if model == "sd3":
            fields["mode"] = (None, "text-to-image")
            fields["model"] = (None, sd3_model)

    try:
        resp = requests.post(
            endpoint,
            headers={"Authorization": f"Bearer {key}", "Accept": "image/*"},
            files=fields,
            timeout=STABILITY_TIMEOUT,
        )
    except requests.RequestException:
        raise StabilityError("Falha de conexão com a Stability AI. Tente novamente.", 502)

    if resp.status_code != 200:
        if resp.status_code == 429:
            raise StabilityError("Limite de requisições da IA excedido. Tente em alguns segundos.", 429)
        if resp.status_code == 402:
            raise StabilityError("Créditos da Stability AI esgotados.", 402)
        if resp.status_code == 403:
            raise StabilityError("Conteúdo bloqueado pela moderação da IA. Ajuste o prompt.", 422)
        raise StabilityError("Erro ao gerar imagem com Stability AI. Tente novamente.", 500)

    # With Accept: image/*, moderation hits arrive as a header on a 200 response.
    finish = resp.headers.get("finish-reason") or resp.headers.get("finish_reason")
    if finish == "CONTENT_FILTERED":
        raise StabilityError("Conteúdo bloqueado pelo filtro de segurança da IA. Ajuste o prompt.", 422)

    if not resp.content:
        raise StabilityError("A Stability AI não retornou uma imagem.", 500)
    return resp.content
