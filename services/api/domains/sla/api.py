from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.db.models import F
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from domains.accounts.permissions import HasPortalAccount, IsDataSoftAdmin, PasswordChangeCompleted
from domains.accounts.roles import DATASOFT_ROLES
from domains.audit.services import append_record
from domains.issues.models import Issue
from domains.tenants.selectors import authorized_rows, portal_organization

from .clock import calculate_sla
from .models import SlaPolicy


class PolicySerializer(serializers.ModelSerializer):
    organization_name = serializers.CharField(
        source="organization.name", read_only=True, allow_null=True
    )

    class Meta:
        model = SlaPolicy
        fields = (
            "id",
            "organization",
            "organization_name",
            "priority",
            "first_response_hours",
            "resolution_hours",
            "at_risk_percent",
            "is_active",
        )

    def validate_at_risk_percent(self, value):
        if not 1 <= value <= 99:
            raise serializers.ValidationError("Must be between 1 and 99.")
        return value

    def validate_first_response_hours(self, value):
        if value < 1:
            raise serializers.ValidationError("Must be at least one hour.")
        return value

    def validate_resolution_hours(self, value):
        if value < 1:
            raise serializers.ValidationError("Must be at least one hour.")
        return value


class SlaTargetSerializer(serializers.Serializer):
    state = serializers.CharField()
    elapsed_hours = serializers.FloatField(required=False)
    remaining_hours = serializers.FloatField(required=False)
    completed = serializers.BooleanField(required=False)
    paused = serializers.BooleanField(required=False)


class SlaSnapshotSerializer(serializers.Serializer):
    issue_id = serializers.IntegerField()
    response = SlaTargetSerializer()
    resolution = SlaTargetSerializer()


class SlaResultsSerializer(serializers.Serializer):
    results = SlaSnapshotSerializer(many=True)


class SlaPrioritySummarySerializer(serializers.Serializer):
    total = serializers.IntegerField()
    breached = serializers.IntegerField()
    breach_rate = serializers.FloatField()


class SlaCountsSerializer(serializers.Serializer):
    ON_TRACK = serializers.IntegerField()
    AT_RISK = serializers.IntegerField()
    BREACHED = serializers.IntegerField()
    MET = serializers.IntegerField()
    NOT_APPLICABLE = serializers.IntegerField()


class SlaSummarySerializer(serializers.Serializer):
    counts = SlaCountsSerializer()
    by_priority = serializers.DictField(child=SlaPrioritySummarySerializer())


def _validate_policy_unique(organization, priority, *, exclude_pk=None):
    policies = SlaPolicy.objects.filter(organization=organization, priority=priority)
    if exclude_pk is not None:
        policies = policies.exclude(pk=exclude_pk)
    if policies.exists():
        raise serializers.ValidationError(
            {"priority": "A policy already exists for this bank and priority."}
        )


def _sla_context():
    policies = list(SlaPolicy.objects.filter(is_active=True))
    policy_map = {(policy.organization_id, policy.priority): policy for policy in policies}
    staff_user_ids = set(
        User.objects.filter(
            account__organization__kind="DATASOFT",
            memberships__organization=F("account__organization"),
            memberships__role__in=DATASOFT_ROLES,
        ).values_list("pk", flat=True)
    )
    return policy_map, staff_user_ids


def _policy_for(issue, policy_map):
    return policy_map.get((issue.organization_id, issue.priority)) or policy_map.get(
        (None, issue.priority)
    )


ADMIN_PERMISSIONS = [IsAuthenticated, HasPortalAccount, PasswordChangeCompleted, IsDataSoftAdmin]
PORTAL_PERMISSIONS = [IsAuthenticated, HasPortalAccount, PasswordChangeCompleted]


def _policy_audit_payload(policy: SlaPolicy) -> dict:
    return {
        "policy_id": policy.pk,
        "organization_id": policy.organization_id,
        "priority": policy.priority,
        "first_response_hours": policy.first_response_hours,
        "resolution_hours": policy.resolution_hours,
        "at_risk_percent": policy.at_risk_percent,
        "is_active": policy.is_active,
    }


class SlaPoliciesView(APIView):
    permission_classes = ADMIN_PERMISSIONS

    @extend_schema(tags=["sla"], responses=PolicySerializer(many=True))
    def get(self, request):
        policies = SlaPolicy.objects.select_related("organization")
        return Response(PolicySerializer(policies, many=True).data)

    @extend_schema(tags=["sla"], request=PolicySerializer, responses={201: PolicySerializer})
    def post(self, request):
        serializer = PolicySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        org = serializer.validated_data.get("organization")
        if org and org.kind != "BANK":
            raise serializers.ValidationError(
                {"organization": "Policy organization must be a bank."}
            )
        _validate_policy_unique(org, serializer.validated_data["priority"])
        try:
            with transaction.atomic():
                policy = serializer.save()
                append_record(
                    organization=portal_organization(request.user),
                    actor=request.user,
                    action="SLA_POLICY_CREATED",
                    payload=_policy_audit_payload(policy),
                )
        except IntegrityError as exc:
            raise serializers.ValidationError(
                {"priority": "A policy already exists for this bank and priority."}
            ) from exc
        return Response(PolicySerializer(policy).data, status=status.HTTP_201_CREATED)


class SlaPolicyDetailView(APIView):
    permission_classes = ADMIN_PERMISSIONS

    @extend_schema(tags=["sla"], responses=PolicySerializer)
    def get(self, request, policy_id):
        policy = get_object_or_404(SlaPolicy.objects.select_related("organization"), pk=policy_id)
        return Response(PolicySerializer(policy).data)

    @extend_schema(tags=["sla"], request=PolicySerializer, responses=PolicySerializer)
    def patch(self, request, policy_id):
        with transaction.atomic():
            policy = get_object_or_404(
                SlaPolicy.objects.select_for_update(),
                pk=policy_id,
            )
            serializer = PolicySerializer(policy, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            org = serializer.validated_data.get("organization", policy.organization)
            if org and org.kind != "BANK":
                raise serializers.ValidationError(
                    {"organization": "Policy organization must be a bank."}
                )
            _validate_policy_unique(
                org,
                serializer.validated_data.get("priority", policy.priority),
                exclude_pk=policy.pk,
            )
            policy = serializer.save()
            append_record(
                organization=portal_organization(request.user),
                actor=request.user,
                action="SLA_POLICY_UPDATED",
                payload=_policy_audit_payload(policy),
            )
        return Response(PolicySerializer(policy).data)

    @extend_schema(tags=["sla"], request=PolicySerializer, responses=PolicySerializer)
    def put(self, request, policy_id):
        with transaction.atomic():
            policy = get_object_or_404(
                SlaPolicy.objects.select_for_update(),
                pk=policy_id,
            )
            serializer = PolicySerializer(policy, data=request.data)
            serializer.is_valid(raise_exception=True)
            org = serializer.validated_data.get("organization")
            if org and org.kind != "BANK":
                raise serializers.ValidationError(
                    {"organization": "Policy organization must be a bank."}
                )
            _validate_policy_unique(
                org, serializer.validated_data["priority"], exclude_pk=policy.pk
            )
            policy = serializer.save()
            append_record(
                organization=portal_organization(request.user),
                actor=request.user,
                action="SLA_POLICY_UPDATED",
                payload=_policy_audit_payload(policy),
            )
        return Response(PolicySerializer(policy).data)

    @extend_schema(tags=["sla"], responses={204: None})
    def delete(self, request, policy_id):
        with transaction.atomic():
            policy = get_object_or_404(SlaPolicy.objects.select_for_update(), pk=policy_id)
            append_record(
                organization=portal_organization(request.user),
                actor=request.user,
                action="SLA_POLICY_DELETED",
                payload=_policy_audit_payload(policy),
            )
            policy.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(
    tags=["sla"],
    parameters=[OpenApiParameter("ids", OpenApiTypes.STR, OpenApiParameter.QUERY)],
    responses=SlaResultsSerializer,
)
class SlaIssuesView(APIView):
    permission_classes = PORTAL_PERMISSIONS

    def get(self, request):
        raw_ids = request.query_params.get("ids", "")
        try:
            ids = [int(value) for value in raw_ids.split(",") if value]
        except ValueError as exc:
            raise serializers.ValidationError(
                {"ids": "Provide comma-separated issue IDs."}
            ) from exc
        if len(ids) > 100:
            raise serializers.ValidationError({"ids": "At most 100 issue IDs are allowed."})
        if any(value < 1 or value > 2_147_483_647 for value in ids):
            raise serializers.ValidationError({"ids": "Issue IDs must be positive and bounded."})
        organization = portal_organization(request.user)
        issues = Issue.objects.select_related("organization").prefetch_related(
            "events__actor", "comments__author"
        )
        rows = authorized_rows(request.user, issues, allow_datasoft=True)
        if organization.kind == "DATASOFT":
            rows = rows.exclude(status="DRAFT")
        policy_map, staff_user_ids = _sla_context()
        now = timezone.now()
        result = [
            calculate_sla(
                issue,
                _policy_for(issue, policy_map),
                now=now,
                staff_user_ids=staff_user_ids,
            )
            for issue in rows.filter(pk__in=ids)
        ]
        return Response({"results": result})


@extend_schema(
    tags=["sla"],
    parameters=[OpenApiParameter("organization", OpenApiTypes.INT, OpenApiParameter.QUERY)],
    responses=SlaSummarySerializer,
)
class SlaSummaryView(APIView):
    permission_classes = PORTAL_PERMISSIONS

    def get(self, request):
        org = portal_organization(request.user)
        issues = Issue.objects.select_related("organization").prefetch_related(
            "events__actor", "comments__author"
        )
        rows = authorized_rows(request.user, issues, allow_datasoft=True)
        if org.kind == "DATASOFT":
            rows = rows.exclude(status="DRAFT")
            bank = request.query_params.get("organization")
            if bank:
                try:
                    bank_id = int(bank)
                except ValueError as exc:
                    raise serializers.ValidationError(
                        {"organization": "Provide a valid bank ID."}
                    ) from exc
                if bank_id < 1 or bank_id > 2_147_483_647:
                    raise serializers.ValidationError({"organization": "Provide a valid bank ID."})
                rows = rows.filter(organization_id=bank_id)
        counts = {key: 0 for key in ("ON_TRACK", "AT_RISK", "BREACHED", "MET", "NOT_APPLICABLE")}
        by_priority = {}
        policy_map, staff_user_ids = _sla_context()
        now = timezone.now()
        for issue in rows:
            snap = calculate_sla(
                issue,
                _policy_for(issue, policy_map),
                now=now,
                staff_user_ids=staff_user_ids,
            )
            states = [
                snap[key]["state"]
                for key in ("response", "resolution")
                if snap[key]["state"] != "NOT_APPLICABLE"
            ]
            if not states:
                counts["NOT_APPLICABLE"] += 1
                continue
            state = (
                "BREACHED"
                if "BREACHED" in states
                else "AT_RISK"
                if "AT_RISK" in states
                else "ON_TRACK"
                if "ON_TRACK" in states
                else "MET"
            )
            counts[state] += 1
            priority = by_priority.setdefault(issue.priority, {"total": 0, "breached": 0})
            priority["total"] += 1
            priority["breached"] += state == "BREACHED"
        for value in by_priority.values():
            value["breach_rate"] = value["breached"] / value["total"] if value["total"] else 0
        return Response({"counts": counts, "by_priority": by_priority})
