"""P10-T6: Discord/Slack alert channels fed by the outbox (synthetic data, no network)."""

from datetime import timedelta

import pytest
from django.utils import timezone

from domains.accounts.roles import Role
from domains.issues.models import Issue, IssueStatus
from domains.notifications import alerts
from domains.notifications.models import AlertChannel, OutboxMessage
from domains.notifications.worker import process_due_webhooks
from domains.products.models import Product

from .conftest import client_for

DISCORD = "https://discord.com/api/webhooks/123456/synthetic-token-abcdef"
SLACK = "https://hooks.slack.com/services/T000/B000/synthetic"

pytestmark = pytest.mark.django_db


@pytest.fixture
def sent(monkeypatch):
    calls: list[tuple[str, dict]] = []

    def fake_post(url: str, body: dict) -> None:
        calls.append((url, body))

    monkeypatch.setattr(alerts, "post_webhook", fake_post)
    monkeypatch.setattr(alerts, "dispatch_soon", lambda: None)
    return calls


def channel(kind="discord", url=DISCORD, events=None, active=True) -> AlertChannel:
    return AlertChannel.objects.create(
        name=f"{kind} ops",
        kind=kind,
        webhook_url=url,
        events=events if events is not None else list(alerts.EVENTS),
        is_active=active,
    )


def submitted_issue(officer, priority="CRITICAL") -> Issue:
    product = Product.objects.create(name=f"Synthetic Core {priority}")
    client = client_for(officer)
    created = client.post(
        "/api/issues/",
        {
            "title": "Card 4111 1111 1111 1111 payments failing @everyone <!channel>",
            "description": "Synthetic outage description with private details.",
            "request_type": "BUG",
            "product": product.pk,
            "priority": priority,
            "environment": "Synthetic UAT",
            "steps_to_reproduce": "Open payments",
            "expected_result": "Payment succeeds",
            "actual_result": "Payment fails",
        },
        format="json",
    )
    assert created.status_code == 201, created.content
    issue_id = created.json()["id"]
    response = client.post(f"/api/issues/{issue_id}/submit/", {"comment": ""}, format="json")
    assert response.status_code == 200, response.content
    return Issue.objects.get(pk=issue_id)


def test_submitting_a_request_queues_one_webhook_per_matching_channel(officer_a, admin, sent):
    discord = channel()
    channel("slack", SLACK, events=["sla_breached"])
    channel("discord", DISCORD + "x", active=False)
    issue = submitted_issue(officer_a)
    rows = OutboxMessage.objects.filter(channel=OutboxMessage.Channel.WEBHOOK)
    assert [row.alert_channel_id for row in rows] == [discord.pk]
    assert rows[0].recipient is None
    assert DISCORD not in str(rows[0].payload)  # the credential is not copied into the outbox

    assert process_due_webhooks() == 1
    assert len(sent) == 1
    url, body = sent[0]
    assert url == DISCORD
    embed = body["embeds"][0]
    text = str(body)
    assert issue.reference in embed["title"]
    assert "Critical" in text
    assert f"/issues/{issue.pk}" in embed["url"]
    assert body["allowed_mentions"] == {"parse": []}
    # Only the ID, title, priority and link: no description, bank or raw card number.
    assert "Synthetic outage" not in text
    assert "4111 1111 1111 1111" not in text
    assert "Northwind" not in text
    assert OutboxMessage.objects.get(pk=rows[0].pk).status == OutboxMessage.Status.SENT
    assert process_due_webhooks() == 0


def test_slack_format_escapes_control_sequences(officer_a, sent):
    channel("slack", SLACK, events=["created"])
    issue = submitted_issue(officer_a, priority="HIGH")
    process_due_webhooks()
    url, body = sent[0]
    assert url == SLACK
    assert "<!channel>" not in body["text"]
    assert "&lt;!channel&gt;" in body["text"]
    assert issue.reference in body["text"] and "High" in body["text"]


def test_failed_delivery_retries_then_dies_without_storing_the_error_text(officer_a, monkeypatch):
    monkeypatch.setattr(alerts, "dispatch_soon", lambda: None)

    def failing(url, body):
        raise alerts.WebhookError("HTTP 500 " + url)

    monkeypatch.setattr(alerts, "post_webhook", failing)
    channel(events=["created"])
    submitted_issue(officer_a)
    row = OutboxMessage.objects.get(channel=OutboxMessage.Channel.WEBHOOK)
    for _ in range(5):
        OutboxMessage.objects.filter(pk=row.pk).update(next_attempt_at=timezone.now())
        process_due_webhooks()
    row.refresh_from_db()
    assert row.status == OutboxMessage.Status.DEAD
    assert row.attempts == 5
    assert "discord.com" not in row.last_error


def test_deactivated_channel_stops_pending_messages(officer_a, sent):
    ops = channel(events=["created"])
    submitted_issue(officer_a)
    AlertChannel.objects.filter(pk=ops.pk).update(is_active=False)
    process_due_webhooks()
    assert sent == []
    row = OutboxMessage.objects.get(channel=OutboxMessage.Channel.WEBHOOK)
    assert row.status == OutboxMessage.Status.DEAD


def test_verification_failure_and_reopen_are_escalations(
    bank_a, officer_a, support, make_user, sent
):
    channel(events=["escalated"])
    verifier = make_user("verifier_a", bank_a, Role.ISSUE_VERIFIER)
    issue = Issue.objects.create(
        organization=bank_a,
        created_by=officer_a,
        submitted_by=officer_a,
        title="Synthetic delivered request",
        priority="HIGH",
        status=IssueStatus.AWAITING_VERIFICATION,
        assignee=support,
        reference="SR-9101",
    )
    response = client_for(verifier).post(
        f"/api/issues/{issue.pk}/fail-verification/",
        {"version": issue.version, "reason": "Still broken"},
        format="json",
    )
    assert response.status_code == 200, response.content
    process_due_webhooks()
    assert len(sent) == 1
    assert "Escalated" in str(sent[0][1])


def test_sla_breach_alert_is_queued_once_per_breach(bank_a, officer_a, sent):
    channel(events=["sla_breached"])
    late = Issue.objects.create(
        organization=bank_a,
        created_by=officer_a,
        submitted_by=officer_a,
        title="Synthetic waiting request",
        priority="CRITICAL",
        status=IssueStatus.SUBMITTED,
        submitted_at=timezone.now() - timedelta(days=3),
        reference="SR-9102",
    )
    Issue.objects.create(
        organization=bank_a,
        created_by=officer_a,
        submitted_by=officer_a,
        title="Synthetic fresh request",
        priority="LOW",
        status=IssueStatus.SUBMITTED,
        submitted_at=timezone.now() - timedelta(days=1),
        reference="SR-9103",
    )
    overdue_delivery = Issue.objects.create(
        organization=bank_a,
        created_by=officer_a,
        submitted_by=officer_a,
        title="Synthetic late delivery",
        priority="MEDIUM",
        status=IssueStatus.IN_PROGRESS,
        submitted_at=timezone.now() - timedelta(days=20),
        tentative_delivery_date=timezone.localdate() - timedelta(days=2),
        reference="SR-9104",
    )
    assert alerts.queue_sla_breach_alerts() == 2
    assert alerts.queue_sla_breach_alerts() == 0
    process_due_webhooks()
    titles = sorted(body["embeds"][0]["title"] for _, body in sent)
    assert titles[0].startswith(late.reference)
    assert titles[1].startswith(overdue_delivery.reference)


def test_admin_manages_channels_without_seeing_the_url(admin, support, officer_a, sent):
    client = client_for(admin)
    created = client.post(
        "/api/alert-channels/",
        {"name": "Ops", "kind": "discord", "webhook_url": DISCORD, "events": ["created"]},
        format="json",
    )
    assert created.status_code == 201, created.content
    body = created.json()
    assert "webhook_url" not in body
    assert DISCORD not in str(body)
    assert body["webhook_hint"].endswith("…abcdef")
    listed = client.get("/api/alert-channels/").json()
    assert DISCORD not in str(listed)
    channel_id = body["id"]

    tested = client.post(f"/api/alert-channels/{channel_id}/test/", format="json")
    assert tested.status_code == 200
    assert sent[-1][0] == DISCORD
    assert "test" in str(sent[-1][1]).lower()

    patched = client.patch(
        f"/api/alert-channels/{channel_id}/", {"is_active": False, "events": []}, format="json"
    )
    assert patched.status_code == 200 and patched.json()["is_active"] is False
    assert AlertChannel.objects.get(pk=channel_id).webhook_url == DISCORD
    assert client.delete(f"/api/alert-channels/{channel_id}/").status_code == 204

    for user in (support, officer_a, None):
        denied = client_for(user)
        assert denied.get("/api/alert-channels/").status_code in (401, 403)
        assert denied.post(
            "/api/alert-channels/",
            {"name": "x", "kind": "discord", "webhook_url": DISCORD, "events": []},
            format="json",
        ).status_code in (401, 403)


@pytest.mark.parametrize(
    ("kind", "url"),
    [
        ("discord", "http://discord.com/api/webhooks/1/abc"),
        ("discord", "https://evil.example/api/webhooks/1/abc"),
        ("discord", "https://discord.com.evil.example/api/webhooks/1/abc"),
        ("discord", "https://169.254.169.254/latest/meta-data"),
        ("discord", SLACK),
        ("slack", DISCORD),
        ("discord", "https://discord.com/other/path"),
    ],
)
def test_webhook_urls_are_restricted_to_the_platform(admin, kind, url):
    response = client_for(admin).post(
        "/api/alert-channels/",
        {"name": "Ops", "kind": kind, "webhook_url": url, "events": ["created"]},
        format="json",
    )
    assert response.status_code == 400
    assert url not in response.content.decode()


def test_unknown_event_names_are_rejected(admin):
    response = client_for(admin).post(
        "/api/alert-channels/",
        {"name": "Ops", "kind": "discord", "webhook_url": DISCORD, "events": ["deleted"]},
        format="json",
    )
    assert response.status_code == 400


def test_failed_test_message_reports_status_only(admin, monkeypatch):
    def failing(url, body):
        raise alerts.WebhookError("HTTP 404")

    monkeypatch.setattr(alerts, "post_webhook", failing)
    ops = channel()
    response = client_for(admin).post(f"/api/alert-channels/{ops.pk}/test/", format="json")
    assert response.status_code == 502
    assert "HTTP 404" in response.json()["detail"]
    assert DISCORD not in response.content.decode()
