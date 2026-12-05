from hashlib import sha256
from typing import Any

from django.conf import settings
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.db.models import QuerySet
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle, SimpleRateThrottle
from rest_framework.views import APIView

from domains.tenants.models import Organization
from domains.tenants.selectors import authorized_rows, portal_organization

from . import services
from .mobile_auth import MobileTokenAuthentication
from .permissions import HasPortalAccount, IsDataSoftAdmin, PasswordChangeCompleted
from .serializers import (
    ChangePasswordSerializer,
    ChangeUsernameSerializer,
    DeviceTokenSerializer,
    DeviceTokenUnregisterSerializer,
    ErrorSerializer,
    ForgotPasswordSerializer,
    LoginSerializer,
    MobileTokenSerializer,
    OrganizationSerializer,
    PortalUserSerializer,
    ProfileUpdateSerializer,
    ResetPasswordSerializer,
    RolesSerializer,
    TemporaryCredentialSerializer,
    UserCreateSerializer,
)

MOBILE_PERMISSIONS = [IsAuthenticated, HasPortalAccount, PasswordChangeCompleted]

INVALID = {"detail": "Invalid username or password.", "code": "invalid_credentials"}
# Explicit lists replace DRF defaults, so the first-login gate must be repeated here.
ADMIN_PERMISSIONS = [IsAuthenticated, HasPortalAccount, PasswordChangeCompleted, IsDataSoftAdmin]
PROFILE_PERMISSIONS = [IsAuthenticated, HasPortalAccount, PasswordChangeCompleted]


class ResetEmailThrottle(SimpleRateThrottle):
    """Additional forgot-password throttle keyed by a normalized, hashed email."""

    scope = "password_reset_email"

    def get_rate(self) -> str:
        return f"{max(1, int(settings.PASSWORD_RESET_RATE_PER_MINUTE))}/min"

    def get_cache_key(self, request: Request, view: APIView) -> str | None:
        try:
            email = str(request.data.get("email", "")).strip().casefold()
        except (AttributeError, TypeError, ValueError):
            return None
        if not email:
            return None
        digest = sha256(email.encode("utf-8")).hexdigest()
        return self.cache_format % {"scope": self.scope, "ident": digest}


def _translate(exc: Exception) -> Exception:
    if isinstance(exc, DjangoPermissionDenied):
        return PermissionDenied(str(exc))
    if isinstance(exc, DjangoValidationError):
        return ValidationError(exc.message_dict if hasattr(exc, "error_dict") else exc.messages)
    return exc


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses={204: None}, tags=["auth"])
    def get(self, request: Request) -> Response:
        return Response(status=status.HTTP_204_NO_CONTENT)


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @extend_schema(
        request=LoginSerializer,
        responses={200: PortalUserSerializer, 401: ErrorSerializer},
        tags=["auth"],
    )
    def post(self, request: Request) -> Response:
        data = LoginSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        user = authenticate(
            request,
            username=data.validated_data["username"],
            password=data.validated_data["password"],
        )
        if user is None or portal_organization(user) is None:
            return Response(INVALID, status=status.HTTP_401_UNAUTHORIZED)
        if services.temporary_credential_expired(user):
            return Response(
                {
                    "detail": "Temporary password expired. Ask an administrator for a reset.",
                    "code": "temporary_credential_expired",
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )
        login(request._request, user)
        return Response(PortalUserSerializer(user).data)


class LogoutView(APIView):
    """Idempotent: anonymous callers get 204. SessionAuthentication still enforces CSRF for
    authenticated sessions, so a 403 here always means the session is still active."""

    permission_classes = [AllowAny]

    @extend_schema(request=None, responses={204: None}, tags=["auth"])
    def post(self, request: Request) -> Response:
        logout(request._request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    permission_classes = [HasPortalAccount]

    @extend_schema(responses=PortalUserSerializer, tags=["auth"])
    def get(self, request: Request) -> Response:
        # Organization is always derived from the session user; headers/query are ignored.
        return Response(PortalUserSerializer(request.user).data)

    @extend_schema(request=ProfileUpdateSerializer, responses=PortalUserSerializer, tags=["auth"])
    def patch(self, request: Request) -> Response:
        data = ProfileUpdateSerializer(data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        allowed = {"full_name", "email"}
        unknown = set(request.data) - allowed
        if unknown:
            raise ValidationError({key: "This field cannot be changed here." for key in unknown})
        try:
            user = services.update_profile(request.user, **data.validated_data)
        except (DjangoValidationError, DjangoPermissionDenied) as exc:
            raise _translate(exc) from exc
        return Response(PortalUserSerializer(user).data)

    def get_permissions(self) -> list[Any]:
        if self.request.method == "PATCH":
            return [permission() for permission in PROFILE_PERMISSIONS]
        return super().get_permissions()


class ChangeUsernameView(APIView):
    permission_classes = PROFILE_PERMISSIONS
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_check"

    @extend_schema(request=ChangeUsernameSerializer, responses=PortalUserSerializer, tags=["auth"])
    def post(self, request: Request) -> Response:
        data = ChangeUsernameSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        unknown = set(request.data) - {"username", "current_password"}
        if unknown:
            raise ValidationError({key: "This field cannot be changed here." for key in unknown})
        try:
            user = services.change_username(request.user, **data.validated_data)
        except (DjangoValidationError, DjangoPermissionDenied) as exc:
            raise _translate(exc) from exc
        except IntegrityError as exc:
            # A concurrent rename can pass the precheck; the unique index remains authoritative.
            raise ValidationError({"username": "Username already exists."}) from exc
        return Response(PortalUserSerializer(user).data)


class ChangePasswordView(APIView):
    permission_classes = [HasPortalAccount]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_check"

    @extend_schema(request=ChangePasswordSerializer, responses=PortalUserSerializer, tags=["auth"])
    def post(self, request: Request) -> Response:
        data = ChangePasswordSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            services.change_password(request.user, **data.validated_data)
        except DjangoValidationError as exc:
            raise _translate(exc) from exc
        update_session_auth_hash(request._request, request.user)
        return Response(PortalUserSerializer(request.user).data)


class ForgotPasswordView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle, ResetEmailThrottle]
    throttle_scope = "password_reset"

    @extend_schema(request=ForgotPasswordSerializer, responses={202: None}, tags=["auth"])
    def post(self, request: Request) -> Response:
        data = ForgotPasswordSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        services.request_password_reset(data.validated_data["email"])
        return Response(status=status.HTTP_202_ACCEPTED)


class ResetPasswordView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    @extend_schema(
        request=ResetPasswordSerializer,
        responses={204: None, 400: ErrorSerializer},
        tags=["auth"],
    )
    def post(self, request: Request) -> Response:
        data = ResetPasswordSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            services.complete_password_reset(
                uid=data.validated_data["uid"],
                raw_token=data.validated_data["token"],
                password=data.validated_data["password"],
            )
        except DjangoValidationError as exc:
            raise _translate(exc) from exc
        return Response(status=status.HTTP_204_NO_CONTENT)


class MobileLoginView(APIView):
    """Password login for the mobile app: issues a revocable bearer token instead of a
    session cookie. Not CSRF-protected because it carries no ambient browser credential."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @extend_schema(
        request=LoginSerializer,
        responses={200: MobileTokenSerializer, 401: ErrorSerializer},
        tags=["auth"],
    )
    def post(self, request: Request) -> Response:
        data = LoginSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        user = authenticate(
            request,
            username=data.validated_data["username"],
            password=data.validated_data["password"],
        )
        if user is None or portal_organization(user) is None:
            return Response(INVALID, status=status.HTTP_401_UNAUTHORIZED)
        if services.temporary_credential_expired(user):
            return Response(
                {
                    "detail": "Temporary password expired. Ask an administrator for a reset.",
                    "code": "temporary_credential_expired",
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )
        token, raw = services.issue_mobile_token(user)
        body = {"user": user, "token": raw, "expires_at": token.expires_at}
        return Response(MobileTokenSerializer(body).data)


class MobileLogoutView(APIView):
    """Idempotent: revokes only the bearer token presented on this request."""

    authentication_classes = [MobileTokenAuthentication]
    permission_classes = [AllowAny]

    @extend_schema(request=None, responses={204: None}, tags=["auth"])
    def post(self, request: Request) -> Response:
        auth = request.auth
        if request.user.is_authenticated and auth is not None:
            services.revoke_mobile_token(request.user, auth)
        return Response(status=status.HTTP_204_NO_CONTENT)


class DeviceTokenView(APIView):
    """Register or unregister this device's push token. Never returns or logs push
    payload content; the token itself is an opaque FCM/APNs identifier."""

    permission_classes = MOBILE_PERMISSIONS

    @extend_schema(request=DeviceTokenSerializer, responses={204: None}, tags=["auth"])
    def post(self, request: Request) -> Response:
        data = DeviceTokenSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        services.register_device_token(request.user, **data.validated_data)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=DeviceTokenUnregisterSerializer, responses={204: None}, tags=["auth"])
    def delete(self, request: Request) -> Response:
        data = DeviceTokenUnregisterSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        services.unregister_device_token(request.user, **data.validated_data)
        return Response(status=status.HTTP_204_NO_CONTENT)


class OrganizationAdminViewSet(mixins.ListModelMixin, viewsets.GenericViewSet[Organization]):
    permission_classes = ADMIN_PERMISSIONS
    serializer_class = OrganizationSerializer
    queryset = Organization.objects.all()

    def get_queryset(self) -> QuerySet[Organization]:
        return authorized_rows(
            self.request.user,
            Organization.objects.all(),
            organization_field="pk",
            allow_datasoft=True,
        )

    @extend_schema(
        request=OrganizationSerializer,
        responses={201: OrganizationSerializer},
        tags=["admin"],
    )
    def create(self, request: Request) -> Response:
        data = OrganizationSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        org = services.register_organization(request.user, **data.validated_data)
        return Response(OrganizationSerializer(org).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=OrganizationSerializer, responses=OrganizationSerializer, tags=["admin"])
    @action(detail=True, methods=["patch"], url_path="contact-email")
    def contact_email(self, request: Request, pk: str | None = None) -> Response:
        org = self.get_object()
        data = OrganizationSerializer(org, data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        contact_email = data.validated_data.get("contact_email")
        if contact_email is None:
            raise ValidationError({"contact_email": "This field is required."})
        org.contact_email = contact_email
        org.contact_email_placeholder = not bool(contact_email.strip())
        org.save(update_fields=["contact_email", "contact_email_placeholder"])
        return Response(OrganizationSerializer(org).data)


@extend_schema(tags=["admin"])
class UserAdminViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet[User]
):
    permission_classes = ADMIN_PERMISSIONS
    serializer_class = PortalUserSerializer

    def get_queryset(self) -> QuerySet[User]:
        qs = (
            User.objects.filter(account__isnull=False)
            .select_related("account__organization")
            .prefetch_related("memberships")
            .order_by("account__organization__name", "username")
        )
        scoped = authorized_rows(
            self.request.user, qs, organization_field="account__organization", allow_datasoft=True
        )
        org = self.request.query_params.get("organization")
        return scoped.filter(account__organization_id=org) if org and org.isdigit() else scoped

    @extend_schema(parameters=[OpenApiParameter("organization", int, required=False)])
    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return super().list(request, *args, **kwargs)

    @extend_schema(request=UserCreateSerializer, responses={201: TemporaryCredentialSerializer})
    def create(self, request: Request) -> Response:
        data = UserCreateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            user, _temporary = services.create_user(request.user, **data.validated_data)
        except (DjangoValidationError, DjangoPermissionDenied) as exc:
            raise _translate(exc) from exc
        email_configured = services.email_delivery_configured()
        body = {
            "user": PortalUserSerializer(user).data,
            "delivery": "email" if email_configured else "console",
        }
        if not email_configured:
            body["temporary_password"] = _temporary
        return Response(body, status=status.HTTP_201_CREATED)

    @extend_schema(request=None, responses=PortalUserSerializer)
    @action(detail=True, methods=["post"])
    def deactivate(self, request: Request, pk: str | None = None) -> Response:
        try:
            user = services.deactivate_user(request.user, self.get_object())
        except (DjangoValidationError, DjangoPermissionDenied) as exc:
            raise _translate(exc) from exc
        return Response(PortalUserSerializer(user).data)

    @extend_schema(request=None, responses=TemporaryCredentialSerializer)
    @action(detail=True, methods=["post"], url_path="reset-password")
    def reset_password(self, request: Request, pk: str | None = None) -> Response:
        user = self.get_object()
        try:
            _temporary = services.force_password_reset(request.user, user)
        except DjangoPermissionDenied as exc:
            raise _translate(exc) from exc
        email_configured = services.email_delivery_configured()
        body = {
            "user": PortalUserSerializer(user).data,
            "delivery": "email" if email_configured else "console",
        }
        if not email_configured:
            body["temporary_password"] = _temporary
        return Response(body)

    @extend_schema(request=RolesSerializer, responses=PortalUserSerializer)
    @action(detail=True, methods=["put"])
    def roles(self, request: Request, pk: str | None = None) -> Response:
        data = RolesSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            user = services.assign_roles(
                request.user, self.get_object(), data.validated_data["roles"]
            )
        except (DjangoValidationError, DjangoPermissionDenied) as exc:
            raise _translate(exc) from exc
        user.refresh_from_db()
        return Response(PortalUserSerializer(user).data)
