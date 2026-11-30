"""P8-T5 follow-ups: known-answer metrics, filters, tenant isolation and range cap."""

from datetime import timedelta

import pytest
from django.utils import timezone

from domains.issues.models import Issue, IssueEvent, IssueStatus

from .conftest import client_for

pytestmark = pytest.mark.django_db
URL = "/api/reports/analytics/"


def make_issue(user, *, status, **fields):
    return Issue.objects.create(
        organization=user.account.organization,
        created_by=user,
        status=status,
        title="Synthetic analytics request",
        request_type="BUG",
        priority="HIGH",
        **fields,
    )


def window() -> dict:
    today = timezone.localdate()
    return {"date_from": (today - timedelta(days=30)).isoformat(), "date_to": today.isoformat()}


def test_aging_wip_flags_only_items_above_the_85th_percentile(officer_a, admin):
    now = timezone.now()
    issues = {}
    for age in (1, 2, 3, 4, 10):
        issues[age] = make_issue(
            officer_a,
            status=IssueStatus.SUBMITTED,
            submitted_at=now - timedelta(days=age),
            last_status_at=now - timedelta(days=age),
        )
    body = client_for(admin).get(URL, window()).json()
    rows = {row["id"]: row for row in body["aging_wip"]}
    assert len(rows) == 5
    for age, issue in issues.items():
        row = rows[issue.reference or str(issue.pk)]
        assert row["days"] == age
        # position 3.4 of [1, 2, 3, 4, 10] gives a threshold of 6.4 days
        assert row["above_85th_percentile"] is (age == 10)


def test_response_and_resolution_percentiles_and_averages(officer_a, admin):
    base = timezone.now() - timedelta(days=5)
    for response_h, resolution_h in zip((1, 2, 3, 4, 10), (10, 20, 30, 40, 100), strict=True):
        issue = make_issue(
            officer_a,
            status=IssueStatus.CLOSED,
            submitted_at=base,
            closed_at=base + timedelta(hours=resolution_h),
        )
        event = IssueEvent.objects.create(
            issue=issue,
            actor=admin,
            kind="ACCEPTED",
            from_status="SUBMITTED",
            to_status="ACCEPTED",
        )
        IssueEvent.objects.filter(pk=event.pk).update(created_at=base + timedelta(hours=response_h))
    body = client_for(admin).get(URL, window()).json()
    response = body["response_time"]["overall"]
    assert response == pytest.approx({"median": 3.0, "p90": 7.6, "average": 4.0})
    resolution = body["resolution_time"]["overall"]
    assert resolution == pytest.approx({"median": 30.0, "p90": 76.0, "average": 40.0})
    assert body["kpis"]["median_first_response_hours"] == pytest.approx(3.0)
    assert body["kpis"]["median_resolution_hours"] == pytest.approx(30.0)


def test_staff_bank_filter_and_bank_user_tenant_isolation(
    officer_a, officer_b, admin, bank_a, bank_b
):
    now = timezone.now()
    make_issue(officer_a, status=IssueStatus.SUBMITTED, submitted_at=now, last_status_at=now)
    make_issue(officer_b, status=IssueStatus.SUBMITTED, submitted_at=now, last_status_at=now)
    make_issue(officer_b, status=IssueStatus.SUBMITTED, submitted_at=now, last_status_at=now)

    everyone = client_for(admin).get(URL, window()).json()
    assert everyone["distributions"]["bank"] == {bank_a.name: 1, bank_b.name: 2}
    only_a = client_for(admin).get(URL, {**window(), "bank": bank_a.pk}).json()
    assert only_a["distributions"]["bank"] == {bank_a.name: 1}
    assert len(only_a["aging_wip"]) == 1

    # A bank user cannot widen scope with the bank parameter.
    own = client_for(officer_a).get(URL, {**window(), "bank": bank_b.pk}).json()
    assert len(own["aging_wip"]) == 1
    assert own["distributions"]["status"] == {"SUBMITTED": 1}
    foreign = client_for(officer_b).get(URL, {**window(), "bank": bank_a.pk}).json()
    assert len(foreign["aging_wip"]) == 2


def test_staff_only_sections_are_absent_for_bank_users(officer_a, admin):
    now = timezone.now()
    make_issue(officer_a, status=IssueStatus.SUBMITTED, submitted_at=now, last_status_at=now)
    bank_body = client_for(officer_a).get(URL, window()).json()
    assert "bank" not in bank_body["distributions"]
    assert "workload" not in bank_body
    assert "suggestion_acceptance" not in bank_body
    staff_body = client_for(admin).get(URL, window()).json()
    assert "bank" in staff_body["distributions"]
    assert "workload" in staff_body
    assert "suggestion_acceptance" in staff_body


def test_anonymous_users_cannot_read_analytics():
    response = client_for(None).get(URL, window())
    assert response.status_code in (401, 403)


def test_date_range_is_capped_at_366_days(admin):
    client = client_for(admin)
    ok = client.get(URL, {"date_from": "2025-01-01", "date_to": "2026-01-02"})
    assert ok.status_code == 200
    too_long = client.get(URL, {"date_from": "2025-01-01", "date_to": "2026-01-03"})
    assert too_long.status_code == 400
    assert "366" in too_long.json()["date"]
    huge = client.get(URL, {"date_from": "2000-01-01", "date_to": "2030-12-31"})
    assert huge.status_code == 400
