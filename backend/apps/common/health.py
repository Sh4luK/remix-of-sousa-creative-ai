from django.db import DatabaseError, connection
from django.http import JsonResponse

HEALTH_PATH = "/api/health/"


class HealthCheckMiddleware:
    """Responde /api/health/ antes de SecurityMiddleware e da validação de Host.

    O healthcheck do container chama http://localhost:8000 sem X-Forwarded-Proto
    e com Host fora de ALLOWED_HOSTS: passar pela pilha normal daria 301/400.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path != HEALTH_PATH:
            return self.get_response(request)
        try:
            connection.ensure_connection()
        except DatabaseError:
            return JsonResponse({"status": "error", "db": "unavailable"}, status=503)
        return JsonResponse({"status": "ok"})
