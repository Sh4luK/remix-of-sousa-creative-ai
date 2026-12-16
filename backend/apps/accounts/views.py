from allauth.socialaccount.providers.google.views import GoogleOAuth2Adapter
from allauth.socialaccount.providers.oauth2.client import OAuth2Client
from dj_rest_auth.registration.views import (
    RegisterView,
    ResendEmailVerificationView,
    SocialLoginView,
    VerifyEmailView,
)
from dj_rest_auth.views import LoginView
from rest_framework.throttling import ScopedRateThrottle
from rest_framework_simplejwt.views import TokenRefreshView

from .throttles import LoginEmailThrottle


class ThrottledLoginView(LoginView):
    throttle_classes = [ScopedRateThrottle, LoginEmailThrottle]
    throttle_scope = "auth"


class ThrottledRegisterView(RegisterView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"


class ThrottledVerifyEmailView(VerifyEmailView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"


class ThrottledResendEmailView(ResendEmailVerificationView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"


class ThrottledTokenRefreshView(TokenRefreshView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "token_refresh"


class GoogleLoginView(SocialLoginView):
    adapter_class = GoogleOAuth2Adapter
    client_class = OAuth2Client
    # Fluxo popup do Google Identity Services (authorization code sem redirect real).
    callback_url = "postmessage"
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"
