from allauth.account.adapter import DefaultAccountAdapter
from django.conf import settings


class AccountAdapter(DefaultAccountAdapter):
    def get_email_confirmation_url(self, request, emailconfirmation):
        # O link do e-mail aponta para o SPA, que faz POST em /verify-email/.
        return f"{settings.FRONTEND_URL.rstrip('/')}/verificar-email/{emailconfirmation.key}"
