"""Fluxo de mídia com storage S3 (R2) simulado pelo moto."""
import io
import tempfile
from contextlib import ExitStack
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage
from django.core.management import call_command
from django.test import override_settings
from PIL import Image
from rest_framework.test import APITestCase

from apps.generations.models import Generation
from apps.products.models import Product

try:
    import boto3
    from moto import mock_aws
    from storages.backends.s3 import S3Storage
except ImportError:  # moto só está em requirements-dev.txt
    mock_aws = None

User = get_user_model()
PRIVATE, PUBLIC, DOMAIN = "pj-private", "pj-public", "media.example.com"


def _webp() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "blue").save(buf, format="WEBP")
    return buf.getvalue()


def _png_file():
    from django.core.files.uploadedfile import SimpleUploadedFile

    buf = io.BytesIO()
    Image.new("RGB", (4, 4), "red").save(buf, format="PNG")
    return SimpleUploadedFile("p.png", buf.getvalue(), content_type="image/png")


@skipUnless(mock_aws, "moto não instalado")
@override_settings(USE_R2=True, STABILITY_KEY="sk-test")
class R2StorageTests(APITestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(mock_aws())
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket=PRIVATE)
        s3.create_bucket(Bucket=PUBLIC)
        self.s3 = s3
        common = {"region_name": "us-east-1", "access_key": "x", "secret_key": "x", "file_overwrite": True}
        self.private = S3Storage(bucket_name=PRIVATE, querystring_auth=True, **common)
        self.public = S3Storage(bucket_name=PUBLIC, custom_domain=DOMAIN, url_protocol="https:",
                                querystring_auth=False, **common)
        # Storage do FileField é resolvido no import do model: troca direto no field.
        stack.enter_context(patch.object(Generation._meta.get_field("image"), "storage", self.private))
        stack.enter_context(patch.object(Product._meta.get_field("image"), "storage", self.public))

        self.user = User.objects.create_user(username="u", email="u@example.com", password="pw")
        self.client.force_authenticate(self.user)

    def _keys(self, bucket):
        return [o["Key"] for o in self.s3.list_objects_v2(Bucket=bucket).get("Contents", [])]

    @patch("apps.generations.services.requests.post")
    def test_generation_goes_to_private_bucket_and_streams_to_owner(self, mock_post):
        mock_post.return_value.status_code = 200
        mock_post.return_value.headers = {}
        mock_post.return_value.content = _webp()
        resp = self.client.post("/api/generations/", {"prompt": "x"}, format="json")
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(len(self._keys(PRIVATE)), 1)
        self.assertEqual(self._keys(PUBLIC), [])

        gen_id = resp.data["generation"]["id"]
        img = self.client.get(f"/api/generations/{gen_id}/image/")
        self.assertEqual(img.status_code, 200)
        self.assertEqual(b"".join(img.streaming_content), _webp())
        self.assertEqual(img["Cache-Control"], "private, max-age=86400")

    def test_product_upload_goes_to_public_bucket_with_custom_domain(self):
        resp = self.client.post("/api/products/upload-image/", {"file": _png_file()}, format="multipart")
        self.assertEqual(resp.status_code, 201)
        self.assertRegex(resp.data["displayUrl"], rf"^https://{DOMAIN}/product-images/[0-9a-f]{{32}}\.webp$")
        self.assertEqual(len(self._keys(PUBLIC)), 1)
        self.assertEqual(self._keys(PRIVATE), [])

    def test_migrate_command_copies_local_files_idempotently(self):
        local_dir = tempfile.mkdtemp()
        local = FileSystemStorage(location=local_dir)
        gen_name = local.save("generated-images/a.webp", ContentFile(_webp()))
        prod_name = local.save("product-images/b.webp", ContentFile(_webp()))
        Generation.objects.bulk_create([Generation(user=self.user, prompt="p", image=gen_name)])
        Product.objects.bulk_create([Product(user=self.user, name="B", image=prod_name)])
        Product.objects.bulk_create([Product(user=self.user, name="Sem imagem")])

        out = io.StringIO()
        call_command("migrate_media_to_r2", "--dry-run", source=local_dir, stdout=out)
        self.assertEqual(self._keys(PRIVATE) + self._keys(PUBLIC), [])
        self.assertIn("copiados=2", out.getvalue())

        call_command("migrate_media_to_r2", source=local_dir, stdout=io.StringIO())
        self.assertEqual(self._keys(PRIVATE), [gen_name])
        self.assertEqual(self._keys(PUBLIC), [prod_name])

        out = io.StringIO()
        call_command("migrate_media_to_r2", source=local_dir, stdout=out)
        self.assertIn("copiados=0 já_existentes=2", out.getvalue())
