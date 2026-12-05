"""Bearer-token authentication for the mobile app. Web keeps session + CSRF unchanged;
this class is additive and only ever authenticates requests that present an
``Authorization: Bearer <token>`` header, so it has no effect on cookie-based requests."""

from hashlib import sha256
from typing import Any

from django.contrib.auth.models import User
from django.utils import timezone
from drf_spectacular.extensions import OpenApiAuthenticationExtension
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.request import Request

from .models import MobileToken

PREFIX = "Bearer "


def _digest(raw_token: str) -> str:
    return sha256(raw_token.encode()).hexdigest()


class MobileTokenAuthentication(BaseAuthentication):
    def authenticate(self, request: Request) -> tuple[User, MobileToken] | None:
        header = request.META.get("HTTP_AUTHORIZATION", "")
        if not header.startswith(PREFIX):
            return None
        raw_token = header[len(PREFIX) :].strip()
        if not raw_token:
            raise AuthenticationFailed("Invalid token.")
        try:
            token = MobileToken.objects.select_related("user", "user__account").get(
                token_hash=_digest(raw_token)
            )
        except MobileToken.DoesNotExist as exc:
            raise AuthenticationFailed("Invalid token.") from exc
        now = timezone.now()
        if token.revoked_at is not None or token.expires_at <= now or not token.user.is_active:
            raise AuthenticationFailed("Invalid token.")
        MobileToken.objects.filter(pk=token.pk).update(last_used_at=now)
        return token.user, token

    def authenticate_header(self, request: Request) -> str:
        return "Bearer"


class MobileTokenAuthenticationScheme(OpenApiAuthenticationExtension):
    target_class = "domains.accounts.mobile_auth.MobileTokenAuthentication"
    name = "mobileTokenAuth"

    def get_security_definition(self, auto_schema: Any) -> dict[str, str]:
        return {"type": "http", "scheme": "bearer"}
