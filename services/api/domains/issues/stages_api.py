import re

from django.db import IntegrityError, transaction
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_field
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from domains.accounts.models import Membership
from domains.accounts.roles import DATASOFT_ROLES
from domains.audit.services import append_record
from domains.search.models import Label
from domains.tenants.models import OrganizationKind
from domains.tenants.selectors import get_authorized_object_or_404, portal_organization

from .api import Conflict, visible_rows
from .models import Issue, IssueEvent, IssueStatus, Priority, RequestType, WorkflowStage
from .serializers import ConfirmedLabelSerializer, IssueSerializer
from .services import mask_sensitive

STAGE_NAME_MAX_LENGTH = 80

BOARD_STATUSES = (
    IssueStatus.SUBMITTED,
    IssueStatus.ACCEPTED,
    IssueStatus.PENDING,
    IssueStatus.IN_PROGRESS,
    IssueStatus.AWAITING_VERIFICATION,
)


def _require_staff(user, *, admin=False):
    organization = portal_organization(user)
    roles = frozenset({"DATASOFT_ADMIN"}) if admin else DATASOFT_ROLES
    if (
        organization is None
        or organization.kind != OrganizationKind.DATASOFT
        or not Membership.objects.filter(
            user=user, organization=organization, role__in=roles
        ).exists()
    ):
        message = (
            "DataSoft Administrator role required." if admin else "DataSoft staff role required."
        )
        raise PermissionDenied(message)


@extend_schema_field(
    {"type": "string", "enum": IssueStatus.values}, component_name="WorkflowStageStatus"
)
class StageStatusField(serializers.ChoiceField):
    pass


class IssueStageSerializer(serializers.ModelSerializer):
    status = StageStatusField(choices=IssueStatus.choices)

    class Meta:
        model = WorkflowStage
        fields = ("id", "status", "name", "color", "position", "is_active")
        read_only_fields = ("id",)

    def validate_name(self, value):
        # Mask first: masking can lengthen the text, so the limit applies afterwards.
        value = mask_sensitive(value.strip()).strip()
        if not value:
            raise serializers.ValidationError("Stage name is required.")
        if len(value) > STAGE_NAME_MAX_LENGTH:
            raise serializers.ValidationError(
                f"Stage name must be at most {STAGE_NAME_MAX_LENGTH} characters after masking."
            )
        return value

    def validate_color(self, value):
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise serializers.ValidationError("Use a six-digit hex colour.")
        return value.upper()


class IssueStageMoveSerializer(serializers.Serializer):
    stage = serializers.IntegerField(min_value=1, allow_null=True)
    version = serializers.IntegerField(min_value=1)


class BoardIssueSerializer(IssueSerializer):
    status = StageStatusField(choices=IssueStatus.choices, read_only=True)
    stage = serializers.IntegerField(source="stage_id", allow_null=True, read_only=True)
    stage_name = serializers.CharField(source="stage.name", allow_null=True, read_only=True)
    stage_color = serializers.CharField(source="stage.color", allow_null=True, read_only=True)

    class Meta(IssueSerializer.Meta):
        fields = (*IssueSerializer.Meta.fields, "stage", "stage_name", "stage_color")


class IssueBoardSerializer(serializers.Serializer):
    stages = IssueStageSerializer(many=True)
    issues = BoardIssueSerializer(many=True)
    labels = ConfirmedLabelSerializer(many=True)
    truncated = serializers.BooleanField()


class StageListView(APIView):
    @extend_schema(responses=IssueStageSerializer(many=True), tags=["workflow"])
    def get(self, request):
        _require_staff(request.user)
        return Response(IssueStageSerializer(WorkflowStage.objects.all(), many=True).data)

    @extend_schema(
        request=IssueStageSerializer,
        responses={201: IssueStageSerializer},
        tags=["workflow"],
    )
    @transaction.atomic
    def post(self, request):
        _require_staff(request.user, admin=True)
        data = IssueStageSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            stage = data.save()
        except IntegrityError as exc:
            raise ValidationError(
                {"name": "A stage with this name already exists for the status."}
            ) from exc
        append_record(
            organization=portal_organization(request.user),
            actor=request.user,
            action="workflow.stage_created",
            payload={"stage_id": stage.pk, "status": stage.status, "name": stage.name},
        )
        return Response(IssueStageSerializer(stage).data, status=status.HTTP_201_CREATED)


class StageDetailView(APIView):
    @extend_schema(request=IssueStageSerializer, responses=IssueStageSerializer, tags=["workflow"])
    @transaction.atomic
    def patch(self, request, stage_id):
        _require_staff(request.user, admin=True)
        if "status" in request.data:
            raise ValidationError({"status": "A stage cannot be moved between lifecycle statuses."})
        stage_status = (
            WorkflowStage.objects.filter(pk=stage_id).values_list("status", flat=True).first()
        )
        if stage_status is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        locked_stages = list(
            WorkflowStage.objects.select_for_update().filter(status=stage_status).order_by("id")
        )
        stage = next((candidate for candidate in locked_stages if candidate.pk == stage_id), None)
        if stage is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        data = IssueStageSerializer(stage, data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        old = {
            "name": stage.name,
            "color": stage.color,
            "position": stage.position,
            "is_active": stage.is_active,
        }
        requested_position = data.validated_data.pop("position", None)
        try:
            stage = data.save()
            if requested_position is not None:
                siblings = sorted(
                    (candidate for candidate in locked_stages if candidate.pk != stage_id),
                    key=lambda candidate: (candidate.position, candidate.pk),
                )
                siblings.insert(min(requested_position, len(siblings)), stage)
                for position, sibling in enumerate(siblings):
                    if sibling.position != position:
                        WorkflowStage.objects.filter(pk=sibling.pk).update(position=position)
                stage.refresh_from_db()
        except IntegrityError as exc:
            raise ValidationError(
                {"name": "A stage with this name already exists for the status."}
            ) from exc
        new = {
            "name": stage.name,
            "color": stage.color,
            "position": stage.position,
            "is_active": stage.is_active,
        }
        if old != new:
            append_record(
                organization=portal_organization(request.user),
                actor=request.user,
                action="workflow.stage_updated",
                payload={"stage_id": stage.pk, "before": old, "after": new},
            )
        return Response(IssueStageSerializer(stage).data)

    @extend_schema(responses={204: None}, tags=["workflow"])
    @transaction.atomic
    def delete(self, request, stage_id):
        _require_staff(request.user, admin=True)
        stage = WorkflowStage.objects.select_for_update().filter(pk=stage_id).first()
        if stage is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        if stage.is_active:
            stage.is_active = False
            stage.save(update_fields=["is_active"])
            append_record(
                organization=portal_organization(request.user),
                actor=request.user,
                action="workflow.stage_deactivated",
                payload={"stage_id": stage.pk},
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class BoardView(APIView):
    @extend_schema(
        responses=IssueBoardSerializer,
        tags=["workflow"],
        parameters=[
            OpenApiParameter("organization", int),
            OpenApiParameter("assignee", str),
            OpenApiParameter("priority", str),
            OpenApiParameter("request_type", str),
            OpenApiParameter("label", int),
        ],
    )
    def get(self, request):
        _require_staff(request.user)
        rows = visible_rows(request.user).filter(status__in=BOARD_STATUSES).select_related("stage")
        filters = {
            "organization": "organization_id",
            "assignee": "assignee_id",
            "priority": "priority",
            "request_type": "request_type",
        }
        for query_key, field in filters.items():
            value = request.query_params.get(query_key)
            if value:
                if (
                    query_key in {"organization", "assignee"}
                    and not (query_key == "assignee" and value == "me")
                    and not value.isdigit()
                ):
                    raise ValidationError({query_key: "Invalid filter."})
                if query_key == "assignee" and value == "me":
                    rows = rows.filter(assignee=request.user)
                else:
                    if query_key == "priority" and value not in Priority.values:
                        raise ValidationError({query_key: "Invalid filter."})
                    if query_key == "request_type" and value not in RequestType.values:
                        raise ValidationError({query_key: "Invalid filter."})
                    rows = rows.filter(**{field: value})
        label = request.query_params.get("label")
        if label:
            if not label.isdigit():
                raise ValidationError({"label": "Invalid filter."})
            rows = rows.filter(label_selection__label_id=int(label))
        matching_issues = list(rows[:501])
        board = {
            "stages": WorkflowStage.objects.all(),
            "issues": matching_issues[:500],
            "truncated": len(matching_issues) > 500,
            "labels": Label.objects.order_by("name"),
        }
        return Response(IssueBoardSerializer(board, context={"request": request}).data)


class StageMoveView(APIView):
    @transaction.atomic
    @extend_schema(request=IssueStageMoveSerializer, responses=IssueSerializer, tags=["workflow"])
    def post(self, request, issue_id):
        _require_staff(request.user)
        data = IssueStageMoveSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        issue = get_authorized_object_or_404(
            request.user,
            Issue.objects.select_for_update().exclude(status=IssueStatus.DRAFT),
            issue_id,
            allow_datasoft=True,
        )
        if issue.version != data.validated_data["version"]:
            raise Conflict()
        stage_id = data.validated_data["stage"]
        stage = (
            WorkflowStage.objects.select_for_update().filter(pk=stage_id, is_active=True).first()
            if stage_id is not None
            else None
        )
        if stage_id is not None and (stage is None or stage.status != issue.status):
            raise ValidationError({"stage": "Choose an active stage for this request status."})
        if issue.stage_id == stage_id:
            return Response(IssueSerializer(issue, context={"request": request}).data)
        prior_stage = issue.stage_id
        issue.stage = stage
        issue.version += 1
        issue.save(update_fields=["stage", "version", "updated_at"])
        IssueEvent.objects.create(
            issue=issue,
            actor=request.user,
            kind="STAGE_CHANGED",
            from_status=issue.status,
            to_status=issue.status,
            details={"from_stage": prior_stage, "to_stage": stage_id},
        )
        append_record(
            organization=issue.organization,
            actor=request.user,
            action="issue.stage_changed",
            payload={"issue_id": issue.pk, "from_stage": prior_stage, "to_stage": stage_id},
        )
        return Response(IssueSerializer(issue, context={"request": request}).data)
