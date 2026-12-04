from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from domains.issues.models import Issue, IssueEvent, IssueStatus, Priority
from domains.notifications.models import Notification
from domains.sla.clock import calculate_sla
from domains.sla.models import SlaPolicy

from .conftest import client_for


@pytest.mark.django_db
def test_policy_api_crud_and_duplicate_validation(admin, bank_a):
    client = client_for(admin)
    base = {
        "priority": "LOW",
        "first_response_hours": 3,
        "resolution_hours": 30,
        "at_risk_percent": 80,
        "is_active": True,
    }
    created_body = {**base, "organization": bank_a.pk}
    created = client.post("/api/sla/policies/", created_body, format="json")
    assert created.status_code == 201
    assert client.post("/api/sla/policies/", created_body, format="json").status_code == 400
    assert (
        client.post("/api/sla/policies/", {**base, "priority": "HIGH"}, format="json").status_code
        == 400
    )
    override = {**base, "organization": bank_a.pk, "priority": "MEDIUM"}
    response = client.post("/api/sla/policies/", override, format="json")
    assert response.status_code == 201
    assert client.post("/api/sla/policies/", override, format="json").status_code == 400
    policy_id = response.data["id"]
    changed = {**override, "resolution_hours": 42}
    assert (
        client.patch(f"/api/sla/policies/{policy_id}/", changed, format="json").status_code == 200
    )
    assert client.put(f"/api/sla/policies/{policy_id}/", changed, format="json").status_code == 200
    default_id = SlaPolicy.objects.get(organization=None, priority="CRITICAL").pk
    assert (
        client.patch(
            f"/api/sla/policies/{default_id}/", {"resolution_hours": 36}, format="json"
        ).status_code
        == 200
    )
    assert (
        client.put(
            f"/api/sla/policies/{default_id}/", {**base, "priority": "CRITICAL"}, format="json"
        ).status_code
        == 200
    )
    assert client.delete(f"/api/sla/policies/{policy_id}/").status_code == 204


@pytest.mark.django_db
def test_rejection_counts_as_first_response_but_stops_resolution(bank_a, officer_a, support):
    submitted = timezone.now() - timedelta(hours=10)
    issue = Issue.objects.create(
        organization=bank_a,
        created_by=officer_a,
        submitted_by=officer_a,
        submitted_at=submitted,
        status=IssueStatus.REJECTED,
        priority=Priority.HIGH,
    )
    event = IssueEvent.objects.create(
        issue=issue,
        actor=support,
        kind="REJECTED",
        from_status=IssueStatus.SUBMITTED,
        to_status=IssueStatus.REJECTED,
        created_at=submitted + timedelta(hours=2),
    )
    IssueEvent.objects.filter(pk=event.pk).update(created_at=submitted + timedelta(hours=2))
    policy = SlaPolicy.objects.get(organization=None, priority=Priority.HIGH)
    snapshot = calculate_sla(issue, policy, now=submitted + timedelta(hours=10))
    assert snapshot["response"]["state"] == "MET"
    assert snapshot["response"]["elapsed_hours"] == 2
    assert snapshot["resolution"]["state"] == "NOT_APPLICABLE"


@pytest.mark.django_db
def test_summary_is_tenant_and_organization_scoped(
    admin, support, bank_a, bank_b, officer_a, officer_b
):
    Issue.objects.create(
        organization=bank_a,
        created_by=officer_a,
        submitted_by=officer_a,
        submitted_at=timezone.now(),
        status=IssueStatus.SUBMITTED,
        priority=Priority.HIGH,
    )
    Issue.objects.create(
        organization=bank_b,
        created_by=officer_b,
        submitted_by=officer_b,
        submitted_at=timezone.now(),
        status=IssueStatus.SUBMITTED,
        priority=Priority.HIGH,
    )
    bank_summary = client_for(officer_a).get("/api/sla/summary/")
    assert sum(bank_summary.data["counts"].values()) == 1
    staff_client = client_for(support)
    selected = staff_client.get(f"/api/sla/summary/?organization={bank_a.pk}")
    assert sum(selected.data["counts"].values()) == 1
    assert (
        staff_client.get("/api/sla/summary/?organization=99999999").data["counts"]["NOT_APPLICABLE"]
        == 0
    )
    assert client_for(admin).get(f"/api/sla/summary/?organization={bank_a.pk}").status_code == 200


@pytest.mark.django_db
def test_at_risk_alerts_only_reach_issue_bank_and_staff(
    bank_a, bank_b, officer_a, officer_b, support
):
    SlaPolicy.objects.filter(organization=None, priority=Priority.HIGH).update(
        first_response_hours=8, resolution_hours=24
    )
    issue = Issue.objects.create(
        organization=bank_a,
        created_by=officer_a,
        submitted_by=officer_a,
        submitted_at=timezone.now() - timedelta(hours=7),
        status=IssueStatus.SUBMITTED,
        priority=Priority.HIGH,
    )
    call_command("sla_scan")
    alerts = Notification.objects.filter(issue=issue, kind="SLA_AT_RISK")
    assert alerts.exists()
    recipients = set(alerts.values_list("recipient_id", flat=True))
    assert officer_a.pk in recipients
    assert support.pk in recipients
    assert officer_b.pk not in recipients


@pytest.mark.django_db
def test_rejected_issue_has_no_resolution_clock_or_sla_alert(bank_a, officer_a, support):
    submitted = timezone.now() - timedelta(days=5)
    issue = Issue.objects.create(
        organization=bank_a,
        created_by=officer_a,
        submitted_by=officer_a,
        submitted_at=submitted,
        status=IssueStatus.REJECTED,
        priority=Priority.HIGH,
    )
    IssueEvent.objects.create(
        issue=issue,
        actor=support,
        kind="REJECTED",
        from_status=IssueStatus.SUBMITTED,
        to_status=IssueStatus.REJECTED,
        created_at=submitted + timedelta(hours=1),
    )
    policy = SlaPolicy.objects.get(organization=None, priority=Priority.HIGH)
    snapshot = calculate_sla(issue, policy, now=timezone.now())
    assert snapshot["response"]["state"] == "BREACHED"
    assert snapshot["response"]["completed"] is True
    assert snapshot["resolution"]["state"] == "NOT_APPLICABLE"
    call_command("sla_scan")
    assert not Notification.objects.filter(issue=issue, kind__startswith="SLA_").exists()


@pytest.mark.django_db
def test_completed_historical_sla_does_not_alert(bank_a, officer_a, support):
    SlaPolicy.objects.filter(organization=None, priority=Priority.HIGH).update(
        first_response_hours=1, resolution_hours=2
    )
    issue = Issue.objects.create(
        organization=bank_a,
        created_by=officer_a,
        submitted_by=officer_a,
        submitted_at=timezone.now() - timedelta(days=2),
        actual_delivery_at=timezone.now() - timedelta(days=1),
        status=IssueStatus.CLOSED,
        priority=Priority.HIGH,
    )
    call_command("sla_scan")
    assert not Notification.objects.filter(issue=issue, kind__startswith="SLA_").exists()
