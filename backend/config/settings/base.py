import environ
from datetime import timedelta
from pathlib import Path

env = environ.Env()

BASE_DIR = Path(__file__).resolve().parent.parent.parent

_env_file = BASE_DIR / ".env"
if _env_file.exists():
    environ.Env.read_env(_env_file)

SECRET_KEY = env("SECRET_KEY")
DEBUG = env.bool("DEBUG", default=False)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=[])

DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
]

THIRD_PARTY_APPS = [
    "rest_framework",
    "rest_framework.authtoken",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "dj_rest_auth",
    "dj_rest_auth.registration",
    "django_cleanup.apps.CleanupConfig",
]

LOCAL_APPS = [
    "apps.common",
    "apps.accounts",
    "apps.branding",
    "apps.products",
    "apps.generations",
    "apps.usage",
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "apps.common.health.HealthCheckMiddleware",  # primeiro: sem redirect HTTPS nem checagem de Host
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": env.db("DATABASE_URL")
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True

STORAGES = {
    # Privado: imagens geradas (servidas só pela view autenticada).
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    # Público: imagens de produto e logos (ver apps.common.storage.public_storage).
    "public": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

# --- Cloudflare R2 (S3-compatível). Ligado quando R2_ACCOUNT_ID está definido. ---
# Dois buckets: o privado nunca tem acesso público; o público é servido por R2_PUBLIC_DOMAIN.
R2_ACCOUNT_ID = env("R2_ACCOUNT_ID", default="")
USE_R2 = bool(R2_ACCOUNT_ID)
if USE_R2:
    _r2 = {
        "endpoint_url": f"https://{R2_ACCOUNT_ID}.r2.cloudflarestorage.com",
        "access_key": env("R2_ACCESS_KEY_ID"),
        "secret_key": env("R2_SECRET_ACCESS_KEY"),
        "region_name": "auto",
        "signature_version": "s3v4",
        "default_acl": None,  # R2 ignora ACLs; acesso é por bucket
        "file_overwrite": True,  # nomes são UUID: evita um HEAD por upload
        "object_parameters": {"CacheControl": "public, max-age=604800"},
    }
    STORAGES["default"] = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            **_r2,
            "bucket_name": env("R2_PRIVATE_BUCKET"),
            "querystring_auth": True,
            "object_parameters": {"CacheControl": "private, max-age=86400"},
        },
    }
    STORAGES["public"] = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            **_r2,
            "bucket_name": env("R2_PUBLIC_BUCKET"),
            "custom_domain": env("R2_PUBLIC_DOMAIN"),  # ex.: media.exemplo.com.br (sem https://)
            "url_protocol": "https:",
            "querystring_auth": False,
        },
    }

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

SITE_ID = 1

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]

# --- DRF ---
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    # Throttle só nas views que declaram throttle_classes (apps.accounts.views).
    "DEFAULT_THROTTLE_RATES": {
        "auth": env("THROTTLE_AUTH_RATE", default="10/min"),
        "login_email": env("THROTTLE_LOGIN_EMAIL_RATE", default="10/hour"),
        "token_refresh": env("THROTTLE_TOKEN_REFRESH_RATE", default="30/min"),
    },
    # Nº de proxies reversos confiáveis à frente do Django (nginx = 1). Sem isso,
    # o IP do throttle seria o do nginx e todos os clientes dividiriam o mesmo balde.
    "NUM_PROXIES": env.int("NUM_PROXIES", default=0),
}

# --- Simple JWT ---
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    # Refresh rotativo + blacklist: logout e rotação invalidam o refresh anterior.
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

# --- Turnstile ---
TURNSTILE_SECRET_KEY = env("TURNSTILE_SECRET_KEY", default="")

# --- Stability AI ---
STABILITY_KEY = env("STABILITY_KEY", default="")
STABILITY_MODEL = env("STABILITY_MODEL", default="core")
STABILITY_SD3_MODEL = env("STABILITY_SD3_MODEL", default="sd3.5-large")

# --- dj-rest-auth ---
REST_AUTH = {
    "USE_JWT": True,
    "JWT_AUTH_HTTPONLY": False,
    "REGISTER_SERIALIZER": "apps.accounts.serializers.TurnstileRegisterSerializer",
    "USER_DETAILS_SERIALIZER": "apps.accounts.serializers.UserDetailsSerializer",
}

# --- allauth (64+) ---
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*", "password2*"]
ACCOUNT_UNIQUE_EMAIL = True
ACCOUNT_EMAIL_VERIFICATION = env("ACCOUNT_EMAIL_VERIFICATION", default="mandatory")
ACCOUNT_CONFIRM_EMAIL_ON_GET = False
ACCOUNT_EMAIL_CONFIRMATION_EXPIRE_DAYS = 3
ACCOUNT_ADAPTER = "apps.accounts.adapter.AccountAdapter"

# URL pública do SPA (links de verificação de e-mail).
FRONTEND_URL = env("FRONTEND_URL", default="http://localhost:5173")

# --- E-mail (EMAIL_URL no formato django-environ: smtp+tls://user:senha@host:587) ---
vars().update(env.email_url("EMAIL_URL", default="consolemail://"))
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="PJ Mídia <no-reply@localhost>")

# --- Uploads ---
# Corpo não-arquivo (JSON com imagens base64 da geração). Alinhado ao nginx (15M).
DATA_UPLOAD_MAX_MEMORY_SIZE = 15 * 1024 * 1024

# --- Google OAuth (login social) ---
# App configurado via env, sem depender de SocialApp no admin/DB.
SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "APP": {
            "client_id": env("GOOGLE_OAUTH_CLIENT_ID", default=""),
            "secret": env("GOOGLE_OAUTH_CLIENT_SECRET", default=""),
            "key": "",
        },
        "SCOPE": ["profile", "email"],
    }
}
SOCIALACCOUNT_STORE_TOKENS = False
SOCIALACCOUNT_AUTO_SIGNUP = True

CORS_ALLOW_ALL_ORIGINS = False

# --- Sentry (opcional; desligado se SENTRY_DSN vazio) ---
SENTRY_DSN = env("SENTRY_DSN", default="")
if SENTRY_DSN:
    import sentry_sdk
    from sentry_sdk.integrations.django import DjangoIntegration

    sentry_sdk.init(
        dsn=SENTRY_DSN,
        integrations=[DjangoIntegration()],
        traces_sample_rate=env.float("SENTRY_TRACES_SAMPLE_RATE", default=0.0),
        environment=env("SENTRY_ENVIRONMENT", default="production"),
        send_default_pii=False,
    )
