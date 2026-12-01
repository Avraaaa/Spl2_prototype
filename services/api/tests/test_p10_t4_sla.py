from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from domains.comments.models import Comment
from domains.issues.models import Issue, IssueEvent, IssueStatus, Priority
from domains.notifications.models import Notification
from domains.sla.clock import calculate_sla
from domains.sla.models import SlaPolicy

from .conftest import client_for


@pytest.mark.django_db
def test_bank_policy_overrides_default_and_policy_crud_is_admin_only(
    admin, support, officer_a, bank_a, bank_b
):
    default = SlaPolicy.objects.get(organization=None, priority=Priority.HIGH)
    specific = SlaPolicy.objects.create(
        organization=bank_a,
        priority=Priority.HIGH,
        first_response_hours=2,
        resolution_hours=12,
    )
    assert SlaPolicy.for_issue(Issue(organization=bank_a, priority=Priority.HIGH)) == specific
    assert SlaPolicy.for_issue(Issue(organization=bank_b, priority=Priority.HIGH)) == default

    assert client_for(admin).get("/api/sla/policies/").status_code == 200
    assert client_for(support).get("/api/sla/policies/").status_code == 403
    assert client_for(officer_a).get("/api/sla/policies/").status_code == 403


@pytest.mark.django_db
def test_sla_clock_countdown_pause_and_breach(bank_a, officer_a):
    submitted = timezone.now() - timedelta(hours=20)
    issue = Issue.objects.create(
        organization=bank_a,
        created_by=officer_a,
        submitted_by=officer_a,
        submitted_at=submitted,
        status=IssueStatus.IN_PROGRESS,
        priority=Priority.HIGH,
    )
    policy = SlaPolicy(
        organization=bank_a,
        priority=Priority.HIGH,
        first_response_hours=4,
        resolution_hours=24,
        at_risk_percent=75,
    )
    snapshot = calculate_sla(issue, policy, now=submitted + timedelta(hours=20))
    assert snapshot["response"]["state"] == "BREACHED"
    assert snapshot["resolution"]["state"] == "AT_RISK"


@pytest.mark.django_db
def test_sla_clock_excludes_time_waiting_for_bank(bank_a, officer_a, support):
    submitted = timezone.now() - timedelta(hours=10)
    issue = Issue.objects.create(
        organization=bank_a,
        created_by=officer_a,
        submitted_by=officer_a,
        submitted_at=submitted,
        status=IssueStatus.IN_PROGRESS,
        priority=Priority.HIGH,
    )
    waiting = IssueEvent.objects.create(
        issue=issue,
        actor=support,
        kind="WAITING_FOR_BANK",
        from_status=IssueStatus.IN_PROGRESS,
        to_status="AWAITING_BANK_INFO",
    )
    resumed = IssueEvent.objects.create(
        issue=issue,
        actor=support,
        kind="BANK_RESPONDED",
        from_status="AWAITING_BANK_INFO",
        to_status=IssueStatus.IN_PROGRESS,
    )
    IssueEvent.objects.filter(pk=waiting.pk).update(created_at=submitted + timedelta(hours=2))
    IssueEvent.objects.filter(pk=resumed.pk).update(created_at=submitted + timedelta(hours=7))
    policy = SlaPolicy(
        organization=bank_a,
        priority=Priority.HIGH,
        first_response_hours=8,
        resolution_hours=24,
    )
    snapshot = calculate_sla(issue, policy, now=submitted + timedelta(hours=10))
    assert snapshot["resolution"]["elapsed_hours"] == 5


@pytest.mark.django_db
def test_first_response_uses_earliest_staff_comment_or_status_change(bank_a, officer_a, support):
    submitted = timezone.now() - timedelta(hours=5)
    issue = Issue.objects.create(
        organization=bank_a,
        created_by=officer_a,
        submitted_by=officer_a,
        submitted_at=submitted,
        status=IssueStatus.AWAITING_VERIFICATION,
        priority=Priority.HIGH,
    )
    event = IssueEvent.objects.create(
        issue=issue,
        actor=support,
        kind="DELIVERED",
        from_status=IssueStatus.IN_PROGRESS,
        to_status=IssueStatus.AWAITING_VERIFICATION,
    )
    comment = Comment.objects.create(issue=issue, author=support, body="Synthetic response")
    IssueEvent.objects.filter(pk=event.pk).update(created_at=submitted + timedelta(hours=2))
    Comment.objects.filter(pk=comment.pk).update(created_at=submitted + timedelta(hours=4))
    policy = SlaPolicy(
        organization=bank_a,
        priority=Priority.HIGH,
        first_response_hours=3,
        resolution_hours=12,
    )
    snapshot = calculate_sla(issue, policy, now=submitted + timedelta(hours=5))
    assert snapshot["response"]["elapsed_hours"] == 2
    assert snapshot["response"]["state"] == "MET"
    assert snapshot["resolution"]["state"] == "MET"


@pytest.mark.django_db
def test_sla_endpoints_are_tenant_scoped(bank_a, bank_b, officer_a, officer_b, support):
    own = Issue.objects.create(
        organization=bank_a,
        created_by=officer_a,
        submitted_by=officer_a,
        submitted_at=timezone.now(),
        status=IssueStatus.SUBMITTED,
        priority=Priority.HIGH,
    )
    other = Issue.objects.create(
        organization=bank_b,
        created_by=officer_b,
        submitted_by=officer_b,
        submitted_at=timezone.now(),
        status=IssueStatus.SUBMITTED,
        priority=Priority.HIGH,
    )
    result = client_for(officer_a).get(f"/api/sla/issues/?ids={own.pk},{other.pk}")
    assert result.status_code == 200
    assert {row["issue_id"] for row in result.data["results"]} == {own.pk}
    assert client_for(support).get("/api/sla/summary/").status_code == 200
    assert client_for().get(f"/api/sla/issues/?ids={own.pk}").status_code == 403


@pytest.mark.django_db
def test_sla_scan_alerts_are_idempotent(bank_a, officer_a, support):
    SlaPolicy.objects.filter(organization=None, priority=Priority.HIGH).update(
        first_response_hours=1, resolution_hours=8
    )
    issue = Issue.objects.create(
        organization=bank_a,
        created_by=officer_a,
        submitted_by=officer_a,
        submitted_at=timezone.now() - timedelta(hours=4),
        status=IssueStatus.SUBMITTED,
        priority=Priority.HIGH,
        reference="SR-SLA-1",
    )
    call_command("sla_scan")
    first_count = Notification.objects.filter(issue=issue, kind="SLA_BREACHED").count()
    call_command("sla_scan")
    assert first_count > 0
    assert Notification.objects.filter(issue=issue, kind="SLA_BREACHED").count() == first_count
