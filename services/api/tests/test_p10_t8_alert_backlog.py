"""P10-T8: no alert flood from an existing backlog, and HTTP 429 backoff (no network)."""

import io
from datetime import timedelta
from email.message import Message
from urllib.error import HTTPError

import pytest
from django.utils import timezone

from domains.issues.models import Issue, IssueStatus
from domains.notifications import alerts
from domains.notifications.models import AlertChannel, OutboxMessage
from domains.notifications.worker import process_due_webhooks

pytestmark = pytest.mark.django_db

DISCORD = "https://discord.com/api/webhooks/123456/synthetic-token-abcdef"


@pytest.fixture(autouse=True)
def no_background(monkeypatch):
    monkeypatch.setattr(alerts, "dispatch_soon", lambda: None)


def sla_channel():
    return AlertChannel.objects.create(
        name="ops", kind="discord", webhook_url=DISCORD, events=[alerts.SLA_BREACHED]
    )


def submitted(bank, officer, ref, days_ago, priority="CRITICAL"):
    return Issue.objects.create(
        organization=bank,
        created_by=officer,
        submitted_by=officer,
        title=f"Synthetic {ref}",
        priority=priority,
        status=IssueStatus.SUBMITTED,
        submitted_at=timezone.now() - timedelta(days=days_ago),
        reference=ref,
    )


def test_old_backlog_does_not_flood_a_channel(bank_a, officer_a):
    sla_channel()
    for index in range(30):
        submitted(bank_a, officer_a, f"SR-OLD-{index}", days_ago=40)
    Issue.objects.create(
        organization=bank_a,
        created_by=officer_a,
        submitted_by=officer_a,
        title="Synthetic long-late delivery",
        priority="LOW",
        status=IssueStatus.IN_PROGRESS,
        submitted_at=timezone.now() - timedelta(days=90),
        tentative_delivery_date=timezone.localdate() - timedelta(days=30),
        reference="SR-OLD-D",
    )
    fresh = submitted(bank_a, officer_a, "SR-NEW", days_ago=2)  # critical: due 1 day
    assert alerts.queue_sla_breach_alerts() == 1
    row = OutboxMessage.objects.get(channel=OutboxMessage.Channel.WEBHOOK)
    assert fresh.reference in str(row.payload)


def test_lookback_is_configurable(settings, bank_a, officer_a):
    settings.SLA_ALERT_LOOKBACK_DAYS = 60
    sla_channel()
    submitted(bank_a, officer_a, "SR-OLD", days_ago=40)
    assert alerts.queue_sla_breach_alerts() == 1


def http_429(retry_after):
    headers = Message()
    if retry_after is not None:
        headers["Retry-After"] = str(retry_after)
    return HTTPError(DISCORD, 429, "Too Many Requests", headers, io.BytesIO(b"{}"))


def test_429_waits_as_asked_without_using_attempts(monkeypatch, bank_a, officer_a):
    sla_channel()
    submitted(bank_a, officer_a, "SR-A", days_ago=2)
    submitted(bank_a, officer_a, "SR-B", days_ago=2, priority="HIGH")
    OutboxMessage.objects.all().delete()
    for issue in Issue.objects.all():
        alerts.queue_alert(issue, alerts.SLA_BREACHED, f"t:{issue.pk}")
    calls = []

    def limited(url, body):
        calls.append(url)
        raise alerts.WebhookRateLimited(120)

    monkeypatch.setattr(alerts, "post_webhook", limited)
    before = timezone.now()
    assert process_due_webhooks() == 0
    assert len(calls) == 1  # the run stops at the first 429 instead of hammering
    rows = list(OutboxMessage.objects.order_by("id"))
    limited_row = next(row for row in rows if row.last_error == "HTTP 429")
    assert limited_row.attempts == 0
    assert limited_row.status == OutboxMessage.Status.PENDING
    assert limited_row.next_attempt_at >= before + timedelta(seconds=119)


@pytest.mark.parametrize(("header", "expected"), [(7, 7.0), (None, 30.0), (99999, 3600.0)])
def test_retry_after_is_read_and_bounded(header, expected):
    assert alerts._retry_after(http_429(header)) == expected


def test_post_webhook_maps_429(monkeypatch):
    class Opener:
        def open(self, request, timeout):
            raise http_429(5)

    monkeypatch.setattr(alerts, "build_opener", lambda *handlers: Opener())
    with pytest.raises(alerts.WebhookRateLimited) as caught:
        alerts.post_webhook(DISCORD, {"content": "x"})
    assert caught.value.retry_after == 5.0
    assert DISCORD not in str(caught.value)


def test_many_new_breaches_become_one_summary_message(monkeypatch, bank_a, officer_a):
    sent = []
    monkeypatch.setattr(alerts, "post_webhook", lambda url, body: sent.append(body))
    sla_channel()
    for index in range(12):
        submitted(bank_a, officer_a, f"SR-B{index:02d}", days_ago=2)
    assert alerts.queue_sla_breach_alerts() == 1
    assert alerts.queue_sla_breach_alerts() == 0  # summarised breaches never repeat
    process_due_webhooks()
    assert len(sent) == 1
    embed = sent[0]["embeds"][0]
    assert embed["title"].startswith("12 requests")
    assert "SR-B00" in embed["title"] and "and 7 more" in embed["title"]
    assert embed["fields"] == []
    summarised = OutboxMessage.objects.filter(payload__has_key="summarised_in")
    assert summarised.count() == 12
    assert set(summarised.values_list("status", flat=True)) == {OutboxMessage.Status.SENT}


def test_a_few_new_breaches_are_sent_individually(monkeypatch, bank_a, officer_a):
    sent = []
    monkeypatch.setattr(alerts, "post_webhook", lambda url, body: sent.append(body))
    sla_channel()
    for index in range(3):
        submitted(bank_a, officer_a, f"SR-C{index}", days_ago=2)
    assert alerts.queue_sla_breach_alerts() == 3
    process_due_webhooks()
    assert sorted(body["embeds"][0]["title"][:7] for body in sent) == [
        "SR-C0 ·",
        "SR-C1 ·",
        "SR-C2 ·",
    ]
