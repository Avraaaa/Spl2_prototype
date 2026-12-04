"""DataSoft Admin management of Discord/Slack alert channels."""

from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.generics import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from domains.accounts.permissions import HasPortalAccount, IsDataSoftAdmin, PasswordChangeCompleted

from . import alerts
from .models import AlertChannel

ADMIN_PERMISSIONS = [IsAuthenticated, HasPortalAccount, PasswordChangeCompleted, IsDataSoftAdmin]


class AlertChannelSerializer(serializers.ModelSerializer):
    webhook_url = serializers.CharField(write_only=True, max_length=500)
    webhook_hint = serializers.SerializerMethodField()
    events = serializers.ListField(
        child=serializers.ChoiceField(choices=sorted(alerts.EVENTS)), allow_empty=True
    )

    class Meta:
        model = AlertChannel
        fields = (
            "id",
            "name",
            "kind",
            "webhook_url",
            "webhook_hint",
            "events",
            "is_active",
            "created_at",
        )
        read_only_fields = ("id", "webhook_hint", "created_at")

    def get_webhook_hint(self, obj: AlertChannel) -> str:
        return alerts.webhook_hint(obj.webhook_url)

    def validate_events(self, value: list[str]) -> list[str]:
        return sorted(set(value))

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        kind = attrs.get("kind", getattr(self.instance, "kind", ""))
        url = attrs.get("webhook_url", getattr(self.instance, "webhook_url", ""))
        if "kind" in attrs or "webhook_url" in attrs:
            try:
                alerts.validate_webhook_url(kind, url.strip())
            except ValueError as exc:
                # The message never echoes the submitted URL.
                raise serializers.ValidationError({"webhook_url": str(exc)}) from None
        if "webhook_url" in attrs:
            attrs["webhook_url"] = attrs["webhook_url"].strip()
        return attrs


class AlertTestResultSerializer(serializers.Serializer):
    detail = serializers.CharField()


class AlertChannelListView(APIView):
    permission_classes = ADMIN_PERMISSIONS

    @extend_schema(responses=AlertChannelSerializer(many=True), tags=["alerts"])
    def get(self, request: Request) -> Response:
        rows = AlertChannel.objects.all()
        return Response(AlertChannelSerializer(rows, many=True).data)

    @extend_schema(
        request=AlertChannelSerializer, responses={201: AlertChannelSerializer}, tags=["alerts"]
    )
    def post(self, request: Request) -> Response:
        data = AlertChannelSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        channel = data.save()
        return Response(AlertChannelSerializer(channel).data, status=status.HTTP_201_CREATED)


class AlertChannelDetailView(APIView):
    permission_classes = ADMIN_PERMISSIONS

    @extend_schema(
        request=AlertChannelSerializer(partial=True),
        responses=AlertChannelSerializer,
        tags=["alerts"],
    )
    def patch(self, request: Request, id: int) -> Response:
        channel = get_object_or_404(AlertChannel, pk=id)
        data = AlertChannelSerializer(channel, data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        return Response(AlertChannelSerializer(data.save()).data)

    @extend_schema(responses={204: None}, tags=["alerts"])
    def delete(self, request: Request, id: int) -> Response:
        get_object_or_404(AlertChannel, pk=id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AlertChannelTestView(APIView):
    permission_classes = ADMIN_PERMISSIONS

    @extend_schema(
        request=None,
        responses={200: AlertTestResultSerializer, 502: AlertTestResultSerializer},
        tags=["alerts"],
    )
    def post(self, request: Request, id: int) -> Response:
        channel = get_object_or_404(AlertChannel, pk=id)
        try:
            alerts.send_test(channel)
        except alerts.WebhookError as exc:
            label = channel.get_kind_display()
            return Response(
                {"detail": f"{label} did not accept the test message ({exc})."},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        return Response({"detail": "Test message sent."})
