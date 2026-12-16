from django.urls import reverse
from rest_framework import serializers

from apps.products.categories import CATEGORY_VALUES

from .models import Generation


class GenerationCreateSerializer(serializers.Serializer):
    """Valida o corpo do POST antes de consumir cota ou chamar a IA."""

    prompt = serializers.CharField(
        max_length=10000,  # limite da Stability
        error_messages={"blank": "Prompt é obrigatório.", "required": "Prompt é obrigatório."},
    )
    width = serializers.IntegerField(min_value=64, max_value=4096, default=1024)
    height = serializers.IntegerField(min_value=64, max_value=4096, default=1024)
    productName = serializers.CharField(max_length=160, required=False, allow_blank=True, default="")
    category = serializers.ChoiceField(choices=CATEGORY_VALUES, required=False, allow_blank=True, default="")
    style = serializers.CharField(max_length=40, required=False, allow_blank=True, default="")
    format = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    productImage = serializers.CharField(required=False, allow_blank=True, default="")
    # Alternativas ao base64: o backend busca a foto (sem CORS/CSP no navegador).
    productId = serializers.IntegerField(required=False, allow_null=True, default=None)
    offImageUrl = serializers.URLField(required=False, allow_blank=True, default="", max_length=500)


class GenerationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Generation
        fields = ("favorite",)  # only writable field via PATCH

    def to_representation(self, instance):
        request = self.context.get("request")
        image_path = reverse("generation-image", args=[instance.pk])
        image_url = request.build_absolute_uri(image_path) if request else image_path
        return {
            "id": str(instance.pk),
            "imageUrl": image_url,
            "prompt": instance.prompt,
            "productName": instance.product_name,
            "category": instance.category,
            "style": instance.style,
            "format": instance.format,
            "createdAt": instance.created_at.isoformat(),
            "favorite": instance.favorite,
        }
