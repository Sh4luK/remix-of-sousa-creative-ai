import io
import tempfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, override_settings
from PIL import Image
from rest_framework.test import APITestCase

from apps.common import images
from apps.common.images import InvalidImage, sanitize_image

User = get_user_model()
_MEDIA = tempfile.mkdtemp()


def _jpeg_with_exif() -> bytes:
    img = Image.new("RGB", (16, 8), "red")
    exif = Image.Exif()
    exif[0x010F] = "SpyCam"  # Make
    exif[0x0112] = 6  # Orientation: rotate 90 CW
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    return buf.getvalue()


def _png(size=(4, 4), mode="RGB") -> bytes:
    buf = io.BytesIO()
    Image.new(mode, size).save(buf, format="PNG")
    return buf.getvalue()


class SanitizeImageTests(SimpleTestCase):
    def test_reencodes_to_webp_without_exif_and_applies_orientation(self):
        out = Image.open(io.BytesIO(sanitize_image(_jpeg_with_exif())))
        self.assertEqual(out.format, "WEBP")
        self.assertFalse(out.getexif())
        self.assertEqual(out.size, (8, 16))

    def test_keeps_alpha(self):
        out = Image.open(io.BytesIO(sanitize_image(_png(mode="RGBA"))))
        self.assertEqual(out.mode, "RGBA")

    def test_drops_trailing_polyglot_bytes(self):
        payload = _png() + b"<script>alert(1)</script>"
        self.assertNotIn(b"<script>", sanitize_image(payload))

    def test_rejects_pixel_bomb_by_header(self):
        with patch.object(images, "MAX_PIXELS", 15), self.assertRaises(InvalidImage):
            sanitize_image(_png())

    def test_rejects_oversized_bytes(self):
        with self.assertRaises(InvalidImage):
            sanitize_image(b"\x00" * (images.MAX_UPLOAD_BYTES + 1))

    def test_rejects_disallowed_format(self):
        buf = io.BytesIO()
        Image.new("RGB", (4, 4)).save(buf, format="GIF")
        with self.assertRaises(InvalidImage):
            sanitize_image(buf.getvalue())

    def test_rejects_garbage(self):
        with self.assertRaises(InvalidImage):
            sanitize_image(b"not an image")

    def test_downscales_large_side(self):
        out = Image.open(io.BytesIO(sanitize_image(_png(size=(4000, 100)))))
        self.assertEqual(max(out.size), images.MAX_OUTPUT_SIDE)


@override_settings(MEDIA_ROOT=_MEDIA)
class UploadEndpointsSanitizeTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="u1", email="u1@example.com", password="pw")
        self.client.force_authenticate(self.user)

    def test_product_upload_stored_as_random_webp(self):
        file = SimpleUploadedFile("minha foto pessoal.jpg", _jpeg_with_exif(), content_type="image/jpeg")
        resp = self.client.post("/api/products/upload-image/", {"file": file}, format="multipart")
        self.assertEqual(resp.status_code, 201)
        self.assertRegex(resp.data["displayUrl"], r"/media/product-images/[0-9a-f]{32}\.webp$")

    def test_brand_logo_stored_as_random_webp(self):
        file = SimpleUploadedFile("logo.png", _png(mode="RGBA"), content_type="image/png")
        resp = self.client.patch("/api/brand/", {"logo": file}, format="multipart")
        self.assertEqual(resp.status_code, 200)
        self.assertRegex(resp.data["logoUrl"], r"/media/brand-logos/[0-9a-f]{32}\.webp$")

    def test_brand_logo_rejects_non_image(self):
        file = SimpleUploadedFile("logo.png", b"<svg onload=alert(1)>", content_type="image/png")
        resp = self.client.patch("/api/brand/", {"logo": file}, format="multipart")
        self.assertEqual(resp.status_code, 400)


class HealthCheckTests(APITestCase):
    def test_ok_without_auth_and_with_unknown_host(self):
        resp = self.client.get("/api/health/", HTTP_HOST="container-internal")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {"status": "ok"})

    @override_settings(SECURE_SSL_REDIRECT=True)
    def test_not_redirected_to_https(self):
        self.assertEqual(self.client.get("/api/health/").status_code, 200)

    def test_db_down_returns_503(self):
        from django.db import DatabaseError

        with patch("apps.common.health.connection.ensure_connection", side_effect=DatabaseError):
            self.assertEqual(self.client.get("/api/health/").status_code, 503)
