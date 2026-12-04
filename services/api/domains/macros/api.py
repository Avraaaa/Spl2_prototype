import re

from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from domains.accounts.roles import DATASOFT_ROLES
from domains.audit.services import append_record
from domains.issues.api import visible_rows
from domains.issues.services import mask_sensitive
from domains.tenants.models import OrganizationKind
from domains.tenants.selectors import get_authorized_object_or_404, portal_organization

from .models import ReplyTemplate
from .serializers import (
    RenderRequestSerializer,
    RenderResponseSerializer,
    ReplyTemplateEditSerializer,
    ReplyTemplateSerializer,
    ReplyTemplateWriteSerializer,
)

PLACEHOLDER = re.compile(r"\{\{([a-z_]+)\}\}")


def require_staff(user):
    organization = portal_organization(user)
    if (
        not user.is_active
        or organization is None
        or organization.kind != OrganizationKind.DATASOFT
        or not user.memberships.filter(organization=organization, role__in=DATASOFT_ROLES).exists()
    ):
        raise PermissionDenied("DataSoft staff role required.")
    return organization


def visible_templates(user):
    require_staff(user)
    return ReplyTemplate.objects.filter(models_q_shared_or_owner(user)).select_related(
        "owner__account"
    )


def models_q_shared_or_owner(user):
    from django.db.models import Q

    return Q(is_shared=True) | Q(owner=user)


class ReplyTemplateListView(APIView):
    @extend_schema(responses=ReplyTemplateSerializer(many=True), tags=["macros"])
    def get(self, request):
        return Response(ReplyTemplateSerializer(visible_templates(request.user), many=True).data)

    @extend_schema(
        request=ReplyTemplateWriteSerializer,
        responses={201: ReplyTemplateSerializer},
        tags=["macros"],
    )
    def post(self, request):
        require_staff(request.user)
        serializer = ReplyTemplateWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        fields = serializer.validated_data.copy()
        fields["body"] = mask_sensitive(fields["body"])
        if len(fields["body"]) > 4000:
            raise ValidationError(
                {"body": "Masked template body must be 4000 characters or fewer."}
            )
        with transaction.atomic():
            template = ReplyTemplate.objects.create(owner=request.user, **fields)
            organization = require_staff(request.user)
            append_record(
                organization=organization,
                actor=request.user,
                action="reply_template_created",
                payload={"template_id": template.pk, "is_shared": template.is_shared},
            )
        return Response(ReplyTemplateSerializer(template).data, status=status.HTTP_201_CREATED)


class ReplyTemplateDetailView(APIView):
    @extend_schema(responses=ReplyTemplateSerializer, tags=["macros"])
    def get(self, request, id):
        template = get_template(request.user, id)
        return Response(ReplyTemplateSerializer(template).data)

    @extend_schema(
        request=ReplyTemplateEditSerializer, responses=ReplyTemplateSerializer, tags=["macros"]
    )
    def patch(self, request, id):
        template = get_owned_template(request.user, id)
        serializer = ReplyTemplateEditSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        fields = serializer.validated_data.copy()
        if "body" in fields:
            fields["body"] = mask_sensitive(fields["body"])
            if len(fields["body"]) > 4000:
                raise ValidationError(
                    {"body": "Masked template body must be 4000 characters or fewer."}
                )
        with transaction.atomic():
            for key, value in fields.items():
                setattr(template, key, value)
            template.save()
            append_record(
                organization=require_staff(request.user),
                actor=request.user,
                action="reply_template_updated",
                payload={"template_id": template.pk, "fields": sorted(fields)},
            )
        return Response(ReplyTemplateSerializer(template).data)

    @extend_schema(responses={204: None}, tags=["macros"])
    def delete(self, request, id):
        template = get_owned_template(request.user, id)
        with transaction.atomic():
            template.delete()
            append_record(
                organization=require_staff(request.user),
                actor=request.user,
                action="reply_template_deleted",
                payload={"template_id": id},
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


def get_template(user, template_id):
    return get_authorized_object_or_404(
        user, visible_templates(user), template_id, allow_datasoft=True
    )


def get_owned_template(user, template_id):
    template = get_template(user, template_id)
    if template.owner_id != user.pk:
        raise PermissionDenied("Only the template owner may change it.")
    return template


class ReplyTemplateRenderView(APIView):
    @extend_schema(
        request=RenderRequestSerializer, responses=RenderResponseSerializer, tags=["macros"]
    )
    def post(self, request, id):
        require_staff(request.user)
        template = get_template(request.user, id)
        serializer = RenderRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        issue = get_authorized_object_or_404(
            request.user,
            visible_rows(request.user),
            serializer.validated_data["issue"],
            allow_datasoft=True,
        )
        values = {
            "reference": issue.reference or "",
            "title": issue.title,
            "bank": issue.organization.name,
            "product": issue.product.name if issue.product_id else "",
            "requester_name": (
                issue.submitted_by.account.full_name
                if issue.submitted_by_id
                else issue.created_by.account.full_name
            ),
            "status": issue.status,
        }
        rendered = PLACEHOLDER.sub(
            lambda match: values.get(match.group(1), match.group(0)), template.body
        )
        return Response({"body": rendered})
