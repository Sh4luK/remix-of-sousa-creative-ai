"""Marca como verificados os e-mails de contas criadas antes da verificação
obrigatória; sem isso, ACCOUNT_EMAIL_VERIFICATION="mandatory" bloquearia o login delas."""
from django.conf import settings
from django.db import migrations


def forwards(apps, schema_editor):
    User = apps.get_model(*settings.AUTH_USER_MODEL.split("."))
    EmailAddress = apps.get_model("account", "EmailAddress")
    for user in User.objects.exclude(email="").iterator():
        updated = EmailAddress.objects.filter(user=user, email__iexact=user.email).update(verified=True)
        if not updated and not EmailAddress.objects.filter(email__iexact=user.email).exists():
            EmailAddress.objects.create(
                user=user,
                email=user.email.lower(),
                verified=True,
                primary=not EmailAddress.objects.filter(user=user, primary=True).exists(),
            )


class Migration(migrations.Migration):
    dependencies = [
        ("account", "0009_emailaddress_unique_primary_email"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
