from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

from apps.accounts import views as accounts

# Rotas com throttle vêm antes dos includes do dj-rest-auth (primeiro match vence).
auth_overrides = [
    path("api/auth/login/", accounts.ThrottledLoginView.as_view(), name="rest_login"),
    path("api/auth/registration/", accounts.ThrottledRegisterView.as_view(), name="rest_register"),
    path(
        "api/auth/registration/verify-email/",
        accounts.ThrottledVerifyEmailView.as_view(),
        name="rest_verify_email",
    ),
    path(
        "api/auth/registration/resend-email/",
        accounts.ThrottledResendEmailView.as_view(),
        name="rest_resend_email",
    ),
    path("api/auth/token/refresh/", accounts.ThrottledTokenRefreshView.as_view(), name="token_refresh"),
    path("api/auth/google/", accounts.GoogleLoginView.as_view(), name="google_login"),
]

urlpatterns = auth_overrides + [
    path("admin/", admin.site.urls),
    path("api/auth/", include("dj_rest_auth.urls")),
    path("api/auth/registration/", include("dj_rest_auth.registration.urls")),
    path("api/brand/", include("apps.branding.urls")),
    path("api/products/", include("apps.products.urls")),
    path("api/generations/", include("apps.generations.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
