from uuid import uuid4

from django.core.files.base import ContentFile
from django.db import connection
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.usage import services as usage
from . import services
from .models import Generation
from .serializers import GenerationCreateSerializer, GenerationSerializer


def _first_error(errors) -> str:
    """Achata erros do DRF para o formato {"error": "msg"} do contrato."""
    value = next(iter(errors.values()))
    return str(value[0] if isinstance(value, list) else value)


class GenerationListCreateView(generics.ListCreateAPIView):
    serializer_class = GenerationSerializer

    def get_queryset(self):
        params = self.request.query_params
        qs = Generation.objects.filter(user=self.request.user).order_by("-created_at", "-id")
        if params.get("favorite") in ("1", "true"):
            qs = qs.filter(favorite=True)
        query = params.get("q", "").strip()
        if query:
            qs = qs.filter(product_name__icontains=query)
        cursor = services.parse_cursor(params.get("cursor"))
        if cursor:
            created_at, pk = cursor
            qs = qs.filter(Q(created_at__lt=created_at) | Q(created_at=created_at, id__lt=pk))
        try:
            limit = int(params.get("limit", 20))
        except (TypeError, ValueError):
            limit = 20
        return qs[: max(1, min(limit, 50))]

    def create(self, request, *args, **kwargs):
        payload = GenerationCreateSerializer(data=request.data)
        if not payload.is_valid():
            return Response({"error": _first_error(payload.errors)}, status=status.HTTP_400_BAD_REQUEST)
        data = payload.validated_data

        # Validações baratas antes de gastar cota.
        try:
            base_image = services.resolve_base_image(
                request.user,
                data_url=data["productImage"],
                product_id=data["productId"],
                off_image_url=data["offImageUrl"],
            )
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        if not usage.consume(request.user):
            return Response(
                {"error": "Limite de 10 gerações por 24h atingido. Tente amanhã."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        # A chamada à IA leva até STABILITY_TIMEOUT: não segura conexão do pool do Postgres
        # durante a espera (o Django reconecta na próxima query).
        if not connection.in_atomic_block:
            connection.close()

        try:
            image_bytes = services.generate(
                data["prompt"], width=data["width"], height=data["height"], base_image=base_image,
            )
        except services.StabilityError as exc:
            usage.refund(request.user)
            return Response({"error": str(exc)}, status=exc.status)

        gen = Generation(
            user=request.user,
            prompt=data["prompt"],
            product_name=data["productName"],
            category=data["category"],
            style=data["style"],
            format=data["format"],
        )
        gen.image.save(f"{uuid4().hex}.webp", ContentFile(image_bytes), save=True)

        out = self.get_serializer(gen).data
        return Response({"imageUrl": out["imageUrl"], "generation": out}, status=status.HTTP_201_CREATED)


class GenerationDetailView(generics.UpdateAPIView, generics.DestroyAPIView):
    serializer_class = GenerationSerializer
    http_method_names = ["patch", "delete"]

    def get_queryset(self):
        return Generation.objects.filter(user=self.request.user)


class GenerationImageView(APIView):
    def get(self, request, pk):
        gen = get_object_or_404(Generation, pk=pk, user=request.user)
        if not gen.image:
            raise Http404
        response = FileResponse(gen.image.open("rb"), content_type="image/webp")
        response["Cache-Control"] = "private, max-age=86400"
        return response
