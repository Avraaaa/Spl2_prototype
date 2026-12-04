from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from domains.accounts.permissions import HasPortalAccount, PasswordChangeCompleted
from domains.accounts.roles import DATASOFT_ROLES
from domains.accounts.services import roles_of
from domains.audit.services import append_record
from domains.tenants.models import Organization
from domains.tenants.selectors import portal_organization

from .models import Announcement
from .serializers import (
    ActiveAnnouncementSerializer,
    AnnouncementOrganizationSerializer,
    AnnouncementSerializer,
)

BASE = [IsAuthenticated, HasPortalAccount, PasswordChangeCompleted]


def staff_only(user) -> bool:
    return bool(set(roles_of(user)) & DATASOFT_ROLES)


class ActiveAnnouncementListView(APIView):
    permission_classes = BASE

    @extend_schema(
        parameters=[OpenApiParameter("product", int)],
        responses=ActiveAnnouncementSerializer(many=True),
    )
    def get(self, request: Request) -> Response:
        organization = portal_organization(request.user)
        if organization is None:
            return Response([])
        now = timezone.now()
        rows = (
            Announcement.objects.filter(is_active=True, starts_at__lte=now)
            .filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now))
            .filter(Q(organizations__isnull=True) | Q(organizations=organization))
        )
        product = request.query_params.get("product")
        if product:
            if not product.isdecimal():
                raise serializers.ValidationError({"product": "Must be a product ID."})
            rows = rows.filter(Q(product_id=product) | Q(product__isnull=True))
        return Response(ActiveAnnouncementSerializer(rows.distinct(), many=True).data)


class AnnouncementOrganizationListView(APIView):
    permission_classes = BASE

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not staff_only(request.user):
            raise PermissionDenied()

    @extend_schema(responses=AnnouncementOrganizationSerializer(many=True))
    def get(self, request: Request) -> Response:
        rows = Organization.objects.filter(kind="BANK", is_active=True)
        return Response(AnnouncementOrganizationSerializer(rows, many=True).data)


class AnnouncementListCreateView(APIView):
    permission_classes = BASE

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not staff_only(request.user):
            raise PermissionDenied()

    @extend_schema(
        parameters=[
            OpenApiParameter("active", str),
            OpenApiParameter("product", int),
            OpenApiParameter("severity", str),
        ],
        responses=AnnouncementSerializer(many=True),
    )
    def get(self, request: Request) -> Response:
        rows = Announcement.objects.all()
        product = request.query_params.get("product")
        if request.query_params.get("active") in {"true", "false"}:
            rows = rows.filter(is_active=request.query_params["active"] == "true")
        if product:
            if not product.isdecimal():
                raise serializers.ValidationError({"product": "Must be a product ID."})
            rows = rows.filter(product_id=product)
        if request.query_params.get("severity"):
            rows = rows.filter(severity=request.query_params["severity"])
        return Response(AnnouncementSerializer(rows, many=True).data)

    @extend_schema(request=AnnouncementSerializer, responses={201: AnnouncementSerializer})
    @transaction.atomic
    def post(self, request: Request) -> Response:
        serializer = AnnouncementSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        announcement = serializer.save(created_by=request.user)
        append_record(
            organization=request.user.account.organization,
            actor=request.user,
            action="announcement.created",
            payload={"announcement_id": announcement.id},
        )
        return Response(AnnouncementSerializer(announcement).data, status=status.HTTP_201_CREATED)


class AnnouncementDetailView(APIView):
    permission_classes = BASE

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not staff_only(request.user):
            raise PermissionDenied()

    @extend_schema(request=AnnouncementSerializer, responses=AnnouncementSerializer)
    @transaction.atomic
    def patch(self, request: Request, announcement_id: int) -> Response:
        announcement = get_object_or_404(Announcement.objects.all(), pk=announcement_id)
        serializer = AnnouncementSerializer(announcement, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        announcement = serializer.save()
        append_record(
            organization=request.user.account.organization,
            actor=request.user,
            action="announcement.updated",
            payload={"announcement_id": announcement.id},
        )
        return Response(AnnouncementSerializer(announcement).data)
