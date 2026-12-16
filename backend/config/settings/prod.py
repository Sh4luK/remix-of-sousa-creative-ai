from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F401, F403

DEBUG = False

# --- Fail-fast: configuração insegura não sobe ---
if not TURNSTILE_SECRET_KEY or TURNSTILE_SECRET_KEY.startswith(("0x_CHANGE_ME", "1x", "2x", "3x")):  # noqa: F405
    raise ImproperlyConfigured("TURNSTILE_SECRET_KEY real é obrigatória em produção.")
if ACCOUNT_EMAIL_VERIFICATION != "mandatory":  # noqa: F405
    raise ImproperlyConfigured('ACCOUNT_EMAIL_VERIFICATION deve ser "mandatory" em produção.')
if EMAIL_BACKEND.endswith(("console.EmailBackend", "locmem.EmailBackend", "dummy.EmailBackend")):  # noqa: F405
    raise ImproperlyConfigured("EMAIL_URL (SMTP) é obrigatório em produção.")
if not FRONTEND_URL.startswith("https://") and env.bool("SECURE_SSL_REDIRECT", default=True):  # noqa: F405
    raise ImproperlyConfigured("FRONTEND_URL deve ser https em produção.")

REST_FRAMEWORK["NUM_PROXIES"] = env.int("NUM_PROXIES", default=1)  # noqa: F405

# Cache compartilhado entre workers do gunicorn (throttle). LocMem é por processo.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "django_cache",
    }
}

CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=[])  # noqa: F405
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])  # noqa: F405

# --- HTTPS / proxy ---
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=True)  # noqa: F405
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SECURE_CONTENT_TYPE_NOSNIFF = True

# --- HSTS (só faz efeito sob HTTPS) ---
SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=31536000)  # noqa: F405
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True

# --- Logging para stdout (capturado pelo Docker) ---
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {"format": "[{levelname}] {asctime} {name}: {message}", "style": "{"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "verbose"},
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False},
    },
}
