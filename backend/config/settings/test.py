import os

os.environ.setdefault("SECRET_KEY", "test-insecure-key-do-not-use-in-production")
os.environ.setdefault("DATABASE_URL", "sqlite://:memory:")
os.environ.setdefault("TURNSTILE_SECRET_KEY", "")
os.environ.setdefault("ACCOUNT_EMAIL_VERIFICATION", "none")

from .base import *  # noqa: E402, F401, F403

# CI roda contra Postgres (TEST_DATABASE_URL); local cai em SQLite em memória.
DATABASES = {
    "default": env.db("TEST_DATABASE_URL", default="sqlite://:memory:"),  # noqa: F405
}

EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

# Throttle desligado por padrão (DummyCache não guarda histórico); testes de throttle usam LocMem.
CACHES = {"default": {"BACKEND": "django.core.cache.backends.dummy.DummyCache"}}
