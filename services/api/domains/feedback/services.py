from django.db import IntegrityError, transaction
from django.db.models import Avg, Count
from rest_framework.exceptions import APIException, NotFound, PermissionDenied, ValidationError

from domains.accounts.roles import BANK_ROLES, DATASOFT_ROLES
from domains.audit.services import append_record
from domains.issues.models import Issue, IssueStatus
from domains.issues.services import mask_sensitive
from domains.tenants.models import OrganizationKind
from domains.tenants.selectors import (
    authorized_rows,
    get_authorized_object_or_404,
    portal_organization,
)

from .models import SatisfactionRating


class Conflict(APIException):
    status_code = 409
    default_detail = "A satisfaction rating already exists for this request."
    default_code = "rating_exists"


@transaction.atomic
def create_rating(*, user, issue_id: int, score: int, comment: str) -> SatisfactionRating:
    organization = portal_organization(user)
    if organization is None or organization.kind != OrganizationKind.BANK:
        from rest_framework.exceptions import PermissionDenied

        raise PermissionDenied("Only client bank users can submit ratings.")
    if not user.memberships.filter(organization=organization, role__in=BANK_ROLES).exists():
        from rest_framework.exceptions import PermissionDenied

        raise PermissionDenied("A bank role is required to submit a rating.")
    issue = get_authorized_object_or_404(user, Issue.objects.select_for_update(), issue_id)
    if issue.status not in (IssueStatus.VERIFIED, IssueStatus.CLOSED):
        raise ValidationError({"issue": "A request can be rated after verification."})
    if SatisfactionRating.objects.filter(issue=issue).exists():
        raise Conflict
    masked_comment = mask_sensitive(comment)
    if len(masked_comment) > 1000:
        raise ValidationError({"comment": "Masked comment must be 1000 characters or fewer."})
    try:
        rating = SatisfactionRating.objects.create(
            organization=organization,
            issue=issue,
            rated_by=user,
            score=score,
            comment=masked_comment,
        )
    except IntegrityError as exc:
        raise Conflict from exc
    append_record(
        organization=organization,
        actor=user,
        action="SATISFACTION_RATED",
        payload={"issue_id": issue.pk, "rating_id": rating.pk, "score": score},
    )
    return rating


def rating_for_user(*, user, issue_id: int) -> SatisfactionRating:
    organization = portal_organization(user)
    if organization is None:
        raise PermissionDenied("A valid portal role is required to read ratings.")
    rows = SatisfactionRating.objects.select_related("issue", "rated_by", "organization")
    if (
        organization.kind == OrganizationKind.DATASOFT
        and user.memberships.filter(organization=organization, role__in=DATASOFT_ROLES).exists()
    ):
        rows = rows.filter(issue_id=issue_id)
    else:
        rows = authorized_rows(user, rows).filter(issue_id=issue_id)
    rating = rows.first()
    if rating is None:
        raise NotFound
    return rating


def rating_summary(*, user, organization_id: int | None = None) -> dict:
    organization = portal_organization(user)
    if organization is None:
        raise PermissionDenied("A valid portal role is required to read rating summaries.")
    rows = SatisfactionRating.objects.select_related("issue", "rated_by")
    if organization.kind == OrganizationKind.BANK:
        rows = authorized_rows(user, rows)
    elif user.memberships.filter(organization=organization, role__in=DATASOFT_ROLES).exists():
        if organization_id is not None:
            rows = rows.filter(organization_id=organization_id)
    else:
        rows = rows.none()
    aggregate = rows.aggregate(average=Avg("score"), count=Count("id"))
    distribution_rows = rows.values("score").annotate(total=Count("id"))
    distribution = {str(score): 0 for score in range(1, 6)}
    distribution.update({str(row["score"]): row["total"] for row in distribution_rows})
    return {
        "average": round(aggregate["average"], 2) if aggregate["average"] is not None else None,
        "count": aggregate["count"],
        "distribution": distribution,
        "recent_comments": list(rows.exclude(comment="").order_by("-created_at", "-pk")[:10]),
    }
