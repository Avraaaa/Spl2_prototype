"""P10-T1 satisfaction rating API and tenant isolation tests."""

import pytest
from rest_framework.test import APIClient

from domains.audit.models import AuditRecord
from domains.issues.models import Issue, IssueStatus

from .conftest import client_for

pytestmark = pytest.mark.django_db


def make_issue(user, status=IssueStatus.VERIFIED):
    return Issue.objects.create(
        organization=user.account.organization,
        created_by=user,
        status=status,
        title="Synthetic verified request",
    )


def test_bank_user_can_rate_verified_issue_once_and_comment_is_masked(officer_a):
    issue = make_issue(officer_a)
    response = client_for(officer_a).post(
        "/api/feedback/ratings/",
        {"issue": issue.pk, "score": 5, "comment": "Contact me at demo@example.test"},
        format="json",
    )

    assert response.status_code == 201
    assert response.json()["score"] == 5
    assert "demo@example.test" not in response.json()["comment"]
    assert "[EMAIL]" in response.json()["comment"]
    assert AuditRecord.objects.filter(
        organization=issue.organization, actor=officer_a, action="SATISFACTION_RATED"
    ).exists()
    issue.refresh_from_db()
    assert issue.status == IssueStatus.VERIFIED
    assert (
        client_for(officer_a)
        .post(
            "/api/feedback/ratings/",
            {"issue": issue.pk, "score": 4, "comment": "Second attempt"},
            format="json",
        )
        .status_code
        == 409
    )


def test_rating_requires_completed_verification_and_valid_score(officer_a):
    issue = make_issue(officer_a, IssueStatus.AWAITING_VERIFICATION)
    client = client_for(officer_a)
    assert (
        client.post(
            "/api/feedback/ratings/", {"issue": issue.pk, "score": 5}, format="json"
        ).status_code
        == 400
    )
    issue.status = IssueStatus.CLOSED
    issue.save(update_fields=["status"])
    assert (
        client.post(
            "/api/feedback/ratings/", {"issue": issue.pk, "score": 6}, format="json"
        ).status_code
        == 400
    )


def test_rating_reads_and_summary_are_tenant_scoped(officer_a, officer_b, admin):
    own = make_issue(officer_a, IssueStatus.CLOSED)
    foreign = make_issue(officer_b, IssueStatus.VERIFIED)
    client_for(officer_a).post(
        "/api/feedback/ratings/", {"issue": own.pk, "score": 4, "comment": "Helpful"}, format="json"
    )
    client_for(officer_b).post(
        "/api/feedback/ratings/",
        {"issue": foreign.pk, "score": 2, "comment": "Synthetic"},
        format="json",
    )

    client = client_for(officer_a)
    assert client.get("/api/feedback/ratings/", {"issue": own.pk}).status_code == 200
    assert client.get("/api/feedback/ratings/", {"issue": foreign.pk}).status_code == 404
    summary = client.get("/api/feedback/summary/").json()
    assert summary["count"] == 1
    assert summary["average"] == 4
    assert summary["distribution"]["4"] == 1
    staff_summary = client_for(admin).get("/api/feedback/summary/").json()
    assert staff_summary["count"] == 2
    assert staff_summary["average"] == 3


def test_users_without_a_bank_role_cannot_read_or_submit_ratings(officer_a, officer_b, admin):
    issue = make_issue(officer_a, IssueStatus.CLOSED)
    anonymous_client = APIClient()
    assert anonymous_client.get("/api/feedback/ratings/", {"issue": issue.pk}).status_code in (
        401,
        403,
    )
    assert anonymous_client.post(
        "/api/feedback/ratings/", {"issue": issue.pk, "score": 5}, format="json"
    ).status_code in (401, 403)
    assert (
        client_for(admin)
        .post("/api/feedback/ratings/", {"issue": issue.pk, "score": 5}, format="json")
        .status_code
        == 403
    )
    assert client_for(officer_b).get("/api/feedback/ratings/", {"issue": issue.pk}).status_code in (
        404,
        403,
    )
    assert client_for(officer_b).post(
        "/api/feedback/ratings/", {"issue": issue.pk, "score": 5}, format="json"
    ).status_code in (404, 403)
