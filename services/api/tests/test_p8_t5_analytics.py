"""P8-T5 analytics metrics and tenant isolation."""

from datetime import timedelta

import pytest
from django.utils import timezone

from domains.issues.models import Issue, IssueEvent, IssueStatus
from domains.products.models import Product
from domains.search.models import SuggestionFeedback

from .conftest import client_for

pytestmark = pytest.mark.django_db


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


def test_analytics_metrics_and_filters_are_tenant_scoped(officer_a, officer_b, admin, bank_b):
    now = timezone.now()
    own = make_issue(
        officer_a,
        status=IssueStatus.CLOSED,
        submitted_at=now - timedelta(days=10),
        closed_at=now,
        actual_delivery_at=now,
        tentative_delivery_date=timezone.localdate() + timedelta(days=1),
        last_status_at=now,
    )
    Issue.objects.filter(pk=own.pk).update(created_at=now - timedelta(days=10))
    submitted = IssueEvent.objects.create(
        issue=own, actor=admin, kind="SUBMITTED", from_status="DRAFT", to_status="SUBMITTED"
    )
    accepted = IssueEvent.objects.create(
        issue=own, actor=admin, kind="ACCEPTED", from_status="SUBMITTED", to_status="ACCEPTED"
    )
    IssueEvent.objects.filter(pk=submitted.pk).update(created_at=now - timedelta(days=10))
    IssueEvent.objects.filter(pk=accepted.pk).update(created_at=now - timedelta(days=9))
    for kind, before, after in (
        ("STARTED", "PENDING", "IN_PROGRESS"),
        ("DELIVERED", "IN_PROGRESS", "AWAITING_VERIFICATION"),
        ("VERIFIED", "AWAITING_VERIFICATION", "VERIFIED"),
        ("CLOSED", "VERIFIED", "CLOSED"),
        ("REOPENED", "CLOSED", "IN_PROGRESS"),
        ("DELIVERED", "IN_PROGRESS", "AWAITING_VERIFICATION"),
        ("VERIFICATION_FAILED", "AWAITING_VERIFICATION", "IN_PROGRESS"),
        ("DELIVERED", "IN_PROGRESS", "AWAITING_VERIFICATION"),
        ("VERIFIED", "AWAITING_VERIFICATION", "VERIFIED"),
        ("CLOSED", "VERIFIED", "CLOSED"),
    ):
        IssueEvent.objects.create(
            issue=own, actor=admin, kind=kind, from_status=before, to_status=after
        )
    foreign = make_issue(officer_b, status=IssueStatus.IN_PROGRESS)
    client = client_for(officer_a)
    response = client.get("/api/reports/analytics/", {"bank": bank_b.pk})
    assert response.status_code == 200
    data = response.json()
    assert data["kpis"]["open_backlog"] == 0
    assert data["kpis"]["median_resolution_hours"] == 240
    assert data["response_time"]["overall"]["median"] == 24
    assert data["sla"]["response_met"] == 1
    assert data["sla"]["delivery_on_time"] == 3
    assert data["kpis"]["reopen_rate_percent"] == 100
    assert data["verification_failed_rate"]["percent"] == 33.33
    assert len(data["cycle_time"]) == 1
    assert data["throughput"]
    assert data["created_vs_closed"]
    assert data["cumulative_flow"]
    assert data["distributions"]["type"] == {"BUG": 1}
    assert data["distributions"]["status"] == {"CLOSED": 1}
    assert "bank" not in data["distributions"]
    assert "workload" not in data
    assert "suggestion_acceptance" not in data
    assert foreign.pk != own.pk
    staff = client_for(admin).get("/api/reports/analytics/").json()
    assert "bank" in staff["distributions"]
    assert "workload" in staff
    assert "suggestion_acceptance" in staff


def test_analytics_empty_range_returns_zeroes(officer_a):
    response = client_for(officer_a).get(
        "/api/reports/analytics/", {"date_from": "2000-01-01", "date_to": "2000-01-02"}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["kpis"]["open_backlog"] == 0
    assert data["created_vs_closed"] == []
    assert data["aging_wip"] == []


def test_analytics_tracks_carryover_and_excludes_out_of_range_events(officer_a, admin):
    now = timezone.now()
    today = timezone.localdate()
    carryover = make_issue(
        officer_a, status=IssueStatus.CLOSED, closed_at=now, submitted_at=now - timedelta(days=7)
    )
    new = make_issue(officer_a, status=IssueStatus.SUBMITTED)
    inactive = make_issue(officer_a, status=IssueStatus.CLOSED, closed_at=now - timedelta(days=12))
    Issue.objects.filter(pk=inactive.pk).update(created_at=now - timedelta(days=15))
    Issue.objects.filter(pk=carryover.pk).update(created_at=now - timedelta(days=8))
    for offset, kind, before, after in (
        (-7, "SUBMITTED", "DRAFT", "SUBMITTED"),
        (-5, "CLOSED", "VERIFIED", "CLOSED"),
        (-3, "REOPENED", "CLOSED", "IN_PROGRESS"),
        (0, "CLOSED", "VERIFIED", "CLOSED"),
    ):
        event = IssueEvent.objects.create(
            issue=carryover, actor=admin, kind=kind, from_status=before, to_status=after
        )
        IssueEvent.objects.filter(pk=event.pk).update(created_at=now + timedelta(days=offset))
    Issue.objects.filter(pk=new.pk).update(created_at=now - timedelta(days=3))
    IssueEvent.objects.create(
        issue=new, actor=admin, kind="SUBMITTED", from_status="DRAFT", to_status="SUBMITTED"
    )

    data = (
        client_for(officer_a)
        .get(
            "/api/reports/analytics/",
            {"date_from": today - timedelta(days=6), "date_to": today - timedelta(days=1)},
        )
        .json()
    )

    flow = data["cumulative_flow"]
    assert flow[0]["SUBMITTED"] == 1
    assert flow[0]["DRAFT"] == 0
    assert flow[0]["CLOSED"] == 1
    assert flow[1]["CLOSED"] == 2
    assert flow[-1]["IN_PROGRESS"] == 1
    assert data["distributions"]["status"] == {"IN_PROGRESS": 1, "DRAFT": 1}
    assert data["kpis"]["open_backlog"] == 1
    assert data["kpis"]["median_resolution_hours"] == 48
    assert flow[-1]["DRAFT"] == 1
    assert sum(point["count"] for point in data["throughput"]) == 1
    assert data["created_vs_closed"][-1]["open_backlog"] == 1


def test_suggestion_feedback_follows_product_and_type_filters(officer_a, admin):
    one = Product.objects.create(name="Analytics Product One")
    two = Product.objects.create(name="Analytics Product Two")
    matching = make_issue(officer_a, status=IssueStatus.IN_PROGRESS, product=one)
    other_product = make_issue(officer_a, status=IssueStatus.IN_PROGRESS, product=two)
    other_type = make_issue(officer_a, status=IssueStatus.IN_PROGRESS, product=one)
    Issue.objects.filter(pk=other_type.pk).update(request_type="FEATURE")
    for issue in (matching, other_product, other_type):
        SuggestionFeedback.objects.create(
            actor=officer_a,
            organization=issue.organization,
            issue=issue,
            kind=SuggestionFeedback.Kind.LABEL,
            accepted=issue == matching,
        )
    results = (
        client_for(admin)
        .get("/api/reports/analytics/", {"product": one.pk, "request_type": "BUG"})
        .json()
    )
    assert results["suggestion_acceptance"]["label"] == {
        "accepted": 1,
        "rejected": 0,
        "rate_percent": 100.0,
    }


def test_analytics_counts_overdue_open_responses_and_keeps_idle_weeks(officer_a):
    now = timezone.now()
    today = timezone.localdate()
    issue = make_issue(
        officer_a, status=IssueStatus.SUBMITTED, submitted_at=now - timedelta(days=20)
    )
    Issue.objects.filter(pk=issue.pk).update(created_at=now - timedelta(days=20))
    results = (
        client_for(officer_a)
        .get(
            "/api/reports/analytics/",
            {"date_from": today - timedelta(days=21), "date_to": today},
        )
        .json()
    )
    assert results["sla"]["response_breached"] == 1
    assert results["sla"]["response_met"] == 0
    assert [point["count"] for point in results["throughput"]] == [0, 0, 0, 0]
    assert results["created_vs_closed"][-1]["open_backlog"] == 1
    assert results["cumulative_flow"][-1]["SUBMITTED"] == 1


def test_analytics_cycle_time_uses_work_before_the_reported_closure(officer_a, admin):
    now = timezone.now()
    today = timezone.localdate()
    issue = make_issue(officer_a, status=IssueStatus.AWAITING_VERIFICATION)
    Issue.objects.filter(pk=issue.pk).update(created_at=now - timedelta(days=20))
    for offset, kind, before, after in (
        (-10, "STARTED", "PENDING", "IN_PROGRESS"),
        (-8, "DELIVERED", "IN_PROGRESS", "AWAITING_VERIFICATION"),
        (-6, "CLOSED", "VERIFIED", "CLOSED"),
        (-5, "REOPENED", "CLOSED", "IN_PROGRESS"),
        (-2, "DELIVERED", "IN_PROGRESS", "AWAITING_VERIFICATION"),
        (-1, "VERIFICATION_FAILED", "AWAITING_VERIFICATION", "IN_PROGRESS"),
        (-0.5, "DELIVERED", "IN_PROGRESS", "AWAITING_VERIFICATION"),
    ):
        event = IssueEvent.objects.create(
            issue=issue, actor=admin, kind=kind, from_status=before, to_status=after
        )
        IssueEvent.objects.filter(pk=event.pk).update(created_at=now + timedelta(days=offset))
    results = (
        client_for(officer_a)
        .get(
            "/api/reports/analytics/",
            {"date_from": today - timedelta(days=15), "date_to": today},
        )
        .json()
    )
    assert [point["cycle_days"] for point in results["cycle_time"]] == [2.0]

    IssueEvent.objects.create(
        issue=issue, actor=admin, kind="CLOSED", from_status="VERIFIED", to_status="CLOSED"
    )
    results = (
        client_for(officer_a)
        .get(
            "/api/reports/analytics/",
            {"date_from": today - timedelta(days=15), "date_to": today},
        )
        .json()
    )
    assert [point["cycle_days"] for point in results["cycle_time"]] == [4.5]


def test_analytics_preserves_delivery_dates_and_reopens_across_windows(officer_a, admin):
    now = timezone.now()
    today = timezone.localdate()
    issue = make_issue(
        officer_a,
        status=IssueStatus.AWAITING_VERIFICATION,
        tentative_delivery_date=today,
        actual_delivery_at=now,
    )
    Issue.objects.filter(pk=issue.pk).update(created_at=now - timedelta(days=20))
    old_due = (today - timedelta(days=10)).isoformat()
    for offset, kind, before, after, details in (
        (-15, "ACCEPTED", "SUBMITTED", "ACCEPTED", {"tentative_delivery_date": old_due}),
        (-8, "DELIVERED", "IN_PROGRESS", "AWAITING_VERIFICATION", {}),
        (-7, "CLOSED", "VERIFIED", "CLOSED", {}),
        (-5, "REOPENED", "CLOSED", "IN_PROGRESS", {}),
        (
            -4,
            "TENTATIVE_DATE_REVISED",
            "IN_PROGRESS",
            "IN_PROGRESS",
            {"from_date": old_due, "to_date": today.isoformat()},
        ),
        (0, "DELIVERED", "IN_PROGRESS", "AWAITING_VERIFICATION", {}),
    ):
        event = IssueEvent.objects.create(
            issue=issue,
            actor=admin,
            kind=kind,
            from_status=before,
            to_status=after,
            details=details,
        )
        IssueEvent.objects.filter(pk=event.pk).update(created_at=now + timedelta(days=offset))
    client = client_for(officer_a)
    past = client.get(
        "/api/reports/analytics/",
        {"date_from": today - timedelta(days=10), "date_to": today - timedelta(days=6)},
    ).json()
    recent = client.get(
        "/api/reports/analytics/",
        {"date_from": today - timedelta(days=6), "date_to": today},
    ).json()
    assert past["sla"]["delivery_late"] == 1
    assert past["sla"]["delivery_on_time"] == 0
    assert recent["sla"]["delivery_late"] == 0
    assert recent["sla"]["delivery_on_time"] == 1
    assert recent["reopen_rate"]["reopened"] == 1
    assert recent["reopen_rate"]["closed"] == 0
    assert recent["reopen_rate"]["reopened_from_closed_cohort"] == 0
    assert recent["kpis"]["reopen_rate_percent"] == 0


def test_analytics_backlog_includes_carryover_without_in_range_activity(officer_a, admin):
    now = timezone.now()
    today = timezone.localdate()
    carryover = make_issue(officer_a, status=IssueStatus.IN_PROGRESS)
    Issue.objects.filter(pk=carryover.pk).update(created_at=now - timedelta(days=20))
    started = IssueEvent.objects.create(
        issue=carryover, actor=admin, kind="STARTED", from_status="PENDING", to_status="IN_PROGRESS"
    )
    IssueEvent.objects.filter(pk=started.pk).update(created_at=now - timedelta(days=10))
    results = (
        client_for(officer_a)
        .get(
            "/api/reports/analytics/",
            {"date_from": today - timedelta(days=5), "date_to": today - timedelta(days=1)},
        )
        .json()
    )
    assert results["kpis"]["open_backlog"] == 1
    assert results["distributions"]["status"] == {}
    assert results["aging_wip"][0]["days"] == 9
    assert results["created_vs_closed"][-1]["open_backlog"] == 1


def test_analytics_legacy_in_progress_without_events_matches_backlog(officer_a):
    now = timezone.now()
    today = timezone.localdate()
    issue = make_issue(officer_a, status=IssueStatus.IN_PROGRESS)
    Issue.objects.filter(pk=issue.pk).update(created_at=now - timedelta(days=10))
    results = (
        client_for(officer_a)
        .get(
            "/api/reports/analytics/",
            {"date_from": today - timedelta(days=5), "date_to": today - timedelta(days=1)},
        )
        .json()
    )
    assert results["kpis"]["open_backlog"] == 1
    assert results["created_vs_closed"][-1]["open_backlog"] == 1
    assert results["cumulative_flow"][-1]["IN_PROGRESS"] == 1
