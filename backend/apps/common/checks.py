from django.conf import settings
from django.core.checks import Tags, Warning, register


@register(Tags.security, deploy=True)
def media_storage_check(app_configs, **kwargs):
    if getattr(settings, "USE_R2", False):
        return []
    return [
        Warning(
            "Mídia em disco local (MEDIA_ROOT): sem backup e presa a um único servidor.",
            hint="Configure R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, "
            "R2_PRIVATE_BUCKET, R2_PUBLIC_BUCKET e R2_PUBLIC_DOMAIN.",
            id="common.W001",
        )
    ]
