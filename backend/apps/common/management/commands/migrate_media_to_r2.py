"""Copia a mídia do disco local (MEDIA_ROOT) para os storages configurados (R2).

Idempotente: pula objetos que já existem no destino. Mantém o mesmo nome, então
nenhuma linha do banco muda. Rode com --dry-run primeiro.
"""
from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.core.management.base import BaseCommand, CommandError

from apps.branding.models import Brand
from apps.generations.models import Generation
from apps.products.models import Product

SOURCES = (
    (Generation, "image"),
    (Product, "image"),
    (Brand, "logo"),
)


class Command(BaseCommand):
    help = "Copia arquivos de MEDIA_ROOT para o R2 (storages 'default' e 'public')."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Só lista o que seria copiado.")
        parser.add_argument("--source", default=str(settings.MEDIA_ROOT), help="Diretório de origem.")

    def handle(self, *args, dry_run: bool, source: str, **options):
        if not getattr(settings, "USE_R2", False):
            raise CommandError("R2 não configurado (R2_ACCOUNT_ID vazio): nada para onde copiar.")

        local = FileSystemStorage(location=source)
        copied = skipped = missing = 0
        for model, field_name in SOURCES:
            field = model._meta.get_field(field_name)
            names = (
                model.objects.exclude(**{field_name: ""})
                .exclude(**{f"{field_name}__isnull": True})
                .values_list(field_name, flat=True)
                .iterator()
            )
            for name in names:
                target = field.storage
                if not local.exists(name):
                    missing += 1
                    self.stderr.write(f"ausente no disco: {name}")
                    continue
                if target.exists(name):
                    skipped += 1
                    continue
                if not dry_run:
                    with local.open(name, "rb") as fh:
                        saved = target.save(name, fh)
                    if saved != name:
                        raise CommandError(f"storage renomeou {name} -> {saved}; abortando.")
                copied += 1
                self.stdout.write(f"{'[dry-run] ' if dry_run else ''}{model.__name__}: {name}")

        self.stdout.write(self.style.SUCCESS(
            f"copiados={copied} já_existentes={skipped} ausentes_no_disco={missing}"
            + (" (dry-run)" if dry_run else "")
        ))
