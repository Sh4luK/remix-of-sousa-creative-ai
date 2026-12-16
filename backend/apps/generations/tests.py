import base64
import io
import tempfile
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.test import override_settings
from PIL import Image
from rest_framework.test import APITestCase

from apps.usage.models import UsageQuota

from .models import Generation

User = get_user_model()
GENERATIONS = "/api/generations/"
_MEDIA = tempfile.mkdtemp()


def _webp_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "blue").save(buf, format="WEBP")
    return buf.getvalue()


def _png_data_url() -> str:
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), "red").save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def _stability_response(status_code=200, headers=None, content=None):
    return MagicMock(
        status_code=status_code,
        headers=headers or {},
        content=_webp_bytes() if content is None else content,
    )


@override_settings(MEDIA_ROOT=_MEDIA, STABILITY_KEY="sk-test", STABILITY_MODEL="core", STABILITY_SD3_MODEL="sd3.5-large")
class GenerationCreateTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="u1", email="u1@example.com", password="pw")
        self.client.force_authenticate(self.user)

    def test_requires_auth(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(GENERATIONS).status_code, 401)

    @patch("apps.generations.services.requests.post")
    def test_text_to_image_success(self, mock_post):
        mock_post.return_value = _stability_response()
        resp = self.client.post(GENERATIONS, {
            "prompt": "arroz na mesa", "width": 1024, "height": 1024,
            "productName": "Arroz", "category": "arroz", "style": "promocional", "format": "1:1",
        }, format="json")
        self.assertEqual(resp.status_code, 201)
        self.assertIn("/api/generations/", resp.data["imageUrl"])
        self.assertEqual(resp.data["generation"]["productName"], "Arroz")
        self.assertEqual(resp.data["generation"]["imageUrl"], resp.data["imageUrl"])
        gen = Generation.objects.get(user=self.user)
        self.assertTrue(gen.image.name.startswith("generated-images/"))
        endpoint = mock_post.call_args.args[0]
        self.assertTrue(endpoint.endswith("/generate/core"))

    @patch("apps.generations.services.requests.post")
    def test_image_to_image_uses_sd3(self, mock_post):
        mock_post.return_value = _stability_response()
        resp = self.client.post(GENERATIONS, {
            "prompt": "produto", "productImage": _png_data_url(),
        }, format="json")
        self.assertEqual(resp.status_code, 201)
        self.assertTrue(mock_post.call_args.args[0].endswith("/generate/sd3"))
        self.assertIn("image", mock_post.call_args.kwargs["files"])

    def test_prompt_required(self):
        resp = self.client.post(GENERATIONS, {"prompt": "  "}, format="json")
        self.assertEqual(resp.status_code, 400)

    def test_invalid_image_rejected(self):
        resp = self.client.post(GENERATIONS, {
            "prompt": "x", "productImage": "data:image/png;base64,bm90YW5pbWFnZQ==",
        }, format="json")
        self.assertEqual(resp.status_code, 400)

    @patch("apps.generations.services.requests.post")
    def test_rate_limit_blocks_eleventh(self, mock_post):
        mock_post.return_value = _stability_response()
        for _ in range(10):
            self.assertEqual(self.client.post(GENERATIONS, {"prompt": "x"}, format="json").status_code, 201)
        self.assertEqual(self.client.post(GENERATIONS, {"prompt": "x"}, format="json").status_code, 429)

    @patch("apps.generations.services.requests.post")
    def test_ai_failure_refunds_quota(self, mock_post):
        mock_post.return_value = _stability_response(status_code=500)
        self.assertEqual(self.client.post(GENERATIONS, {"prompt": "x"}, format="json").status_code, 500)
        self.assertEqual(UsageQuota.objects.get(user=self.user).count, 0)

    @patch("apps.generations.services.requests.post")
    def test_invalid_fields_rejected_before_quota_and_ai(self, mock_post):
        for body in (
            {"prompt": "x", "productName": "a" * 161},
            {"prompt": "x", "category": "inexistente"},
            {"prompt": "x", "width": 0},
            {"prompt": "x" * 10001},
        ):
            resp = self.client.post(GENERATIONS, body, format="json")
            self.assertEqual(resp.status_code, 400, body)
            self.assertIn("error", resp.data)
        mock_post.assert_not_called()
        self.assertFalse(UsageQuota.objects.filter(user=self.user, count__gt=0).exists())

    @patch("apps.generations.services.requests.post")
    def test_stability_payment_required(self, mock_post):
        mock_post.return_value = _stability_response(status_code=402)
        self.assertEqual(self.client.post(GENERATIONS, {"prompt": "x"}, format="json").status_code, 402)

    @patch("apps.generations.services.requests.post")
    def test_stability_moderation_maps_to_422(self, mock_post):
        mock_post.return_value = _stability_response(status_code=403)
        self.assertEqual(self.client.post(GENERATIONS, {"prompt": "x"}, format="json").status_code, 422)

    @patch("apps.generations.services.requests.post")
    def test_content_filtered_header_maps_to_422(self, mock_post):
        mock_post.return_value = _stability_response(headers={"finish-reason": "CONTENT_FILTERED"})
        self.assertEqual(self.client.post(GENERATIONS, {"prompt": "x"}, format="json").status_code, 422)


@override_settings(MEDIA_ROOT=_MEDIA, STABILITY_KEY="sk-test", STABILITY_MODEL="core", STABILITY_SD3_MODEL="sd3.5-large")
class GenerationListDetailTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="u1", email="u1@example.com", password="pw")
        self.other = User.objects.create_user(username="u2", email="u2@example.com", password="pw")
        self.client.force_authenticate(self.user)

    def _make(self, user, **kwargs):
        gen = Generation.objects.create(user=user, prompt="p", **kwargs)
        gen.image.save("x.webp", io.BytesIO(_webp_bytes()), save=True)
        return gen

    def test_list_filters_by_user(self):
        self._make(self.user, product_name="Meu")
        self._make(self.other, product_name="Dele")
        resp = self.client.get(GENERATIONS)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual([g["productName"] for g in resp.data], ["Meu"])

    def test_cursor_pagination(self):
        a = self._make(self.user, product_name="A")
        b = self._make(self.user, product_name="B")
        resp = self.client.get(GENERATIONS, {"cursor": f"{b.created_at.isoformat()}|{b.id}"})
        ids = [g["id"] for g in resp.data]
        self.assertEqual(ids, [str(a.id)])

    def test_cursor_does_not_skip_same_timestamp(self):
        gens = [self._make(self.user, product_name=str(i)) for i in range(3)]
        same = gens[0].created_at
        Generation.objects.filter(id__in=[g.id for g in gens]).update(created_at=same)
        first = self.client.get(GENERATIONS, {"limit": 2}).data
        last = first[-1]
        rest = self.client.get(GENERATIONS, {"limit": 2, "cursor": f"{last['createdAt']}|{last['id']}"}).data
        ids = [g["id"] for g in first + rest]
        self.assertEqual(sorted(ids), sorted(str(g.id) for g in gens))
        self.assertEqual(len(set(ids)), 3)

    def test_filters_favorite_and_query(self):
        self._make(self.user, product_name="Arroz", favorite=True)
        self._make(self.user, product_name="Feijão")
        favs = self.client.get(GENERATIONS, {"favorite": "1"}).data
        self.assertEqual([g["productName"] for g in favs], ["Arroz"])
        found = self.client.get(GENERATIONS, {"q": "feij"}).data
        self.assertEqual([g["productName"] for g in found], ["Feijão"])

    def test_patch_favorite(self):
        gen = self._make(self.user)
        resp = self.client.patch(f"{GENERATIONS}{gen.id}/", {"favorite": True}, format="json")
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data["favorite"])
        gen.refresh_from_db()
        self.assertTrue(gen.favorite)

    def test_delete_only_own(self):
        mine = self._make(self.user)
        theirs = self._make(self.other)
        self.assertEqual(self.client.delete(f"{GENERATIONS}{mine.id}/").status_code, 204)
        self.assertEqual(self.client.delete(f"{GENERATIONS}{theirs.id}/").status_code, 404)

    def test_image_served_to_owner_only(self):
        gen = self._make(self.user)
        url = f"{GENERATIONS}{gen.id}/image/"
        owner_resp = self.client.get(url)
        self.assertEqual(owner_resp.status_code, 200)
        self.assertEqual(owner_resp["Content-Type"], "image/webp")
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(url).status_code, 401)


def _png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), "red").save(buf, format="PNG")
    return buf.getvalue()


@override_settings(MEDIA_ROOT=_MEDIA, STABILITY_KEY="sk-test", STABILITY_MODEL="core", STABILITY_SD3_MODEL="sd3.5-large")
class ServerSideProductImageTests(APITestCase):
    def setUp(self):
        from apps.products.models import Product

        self.Product = Product
        self.user = User.objects.create_user(username="u1", email="u1@example.com", password="pw")
        self.other = User.objects.create_user(username="u2", email="u2@example.com", password="pw")
        self.client.force_authenticate(self.user)

    def _post(self, **extra):
        return self.client.post(GENERATIONS, {"prompt": "x", **extra}, format="json")

    @patch("apps.generations.services.requests.post")
    def test_catalog_product_image_read_from_storage(self, mock_post):
        from django.core.files.base import ContentFile

        mock_post.return_value = _stability_response()
        product = self.Product(user=self.user, name="Arroz")
        product.image.save("p.png", ContentFile(_png_bytes()), save=True)
        self.assertEqual(self._post(productId=product.id).status_code, 201)
        self.assertTrue(mock_post.call_args.args[0].endswith("/generate/sd3"))

    @patch("apps.generations.services.requests.post")
    def test_other_users_product_rejected_without_ai_call(self, mock_post):
        product = self.Product.objects.create(user=self.other, name="Dele")
        resp = self._post(productId=product.id)
        self.assertEqual(resp.status_code, 400)
        mock_post.assert_not_called()

    @patch("apps.products.services.requests.get")
    @patch("apps.generations.services.requests.post")
    def test_off_url_fetched_only_from_allowlisted_https_host(self, mock_post, mock_get):
        mock_post.return_value = _stability_response()
        for url in (
            "http://images.openfoodfacts.org/a.jpg",
            "https://169.254.169.254/latest/meta-data",
            "https://images.openfoodfacts.org.evil.com/a.jpg",
            "https://images.openfoodfacts.org:8443/a.jpg",
        ):
            self.assertEqual(self._post(offImageUrl=url).status_code, 201)
        mock_get.assert_not_called()
        # sem foto válida: text-to-image (core), não sd3
        self.assertTrue(mock_post.call_args.args[0].endswith("/generate/core"))

    @patch("apps.products.services.requests.get")
    @patch("apps.generations.services.requests.post")
    def test_off_url_used_for_img2img_without_redirects(self, mock_post, mock_get):
        mock_post.return_value = _stability_response()
        res = MagicMock(status_code=200)
        res.raw.read.return_value = _png_bytes()
        mock_get.return_value.__enter__.return_value = res
        self.assertEqual(self._post(offImageUrl="https://images.openfoodfacts.org/p/1.jpg").status_code, 201)
        self.assertFalse(mock_get.call_args.kwargs["allow_redirects"])
        self.assertTrue(mock_post.call_args.args[0].endswith("/generate/sd3"))
