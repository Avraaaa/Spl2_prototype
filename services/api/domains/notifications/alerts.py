"""Team chat alerts (Discord, Slack) delivered through the durable outbox.

Messages carry only the request reference, title, priority and a portal link.
Titles are already masked when a draft is saved. Webhook URLs are credentials:
they stay in AlertChannel and are never copied into outbox rows, logs or API
responses.
"""

import json
import logging
import threading
from datetime import timedelta
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from django.conf import settings
from django.db import close_old_connections, transaction
from django.db.models import Q
from django.utils import timezone

from domains.issues.models import Issue, IssueEvent, IssueStatus, Priority

from .models import AlertChannel, OutboxMessage

logger = logging.getLogger(__name__)

CREATED = "created"
ESCALATED = "escalated"
SLA_BREACHED = "sla_breached"
EVENTS = {
    CREATED: "New request",
    ESCALATED: "Escalated",
    SLA_BREACHED: "SLA breached",
}
# A request that comes back after delivery or closure needs immediate attention.
ESCALATION_KINDS = frozenset({"VERIFICATION_FAILED", "REOPENED"})

ALLOWED_HOSTS = {
    AlertChannel.Kind.DISCORD: (
        {"discord.com", "discordapp.com", "ptb.discord.com", "canary.discord.com"},
        "/api/webhooks/",
    ),
    AlertChannel.Kind.SLACK: ({"hooks.slack.com"}, "/services/"),
}
PRIORITY_COLOURS = {
    Priority.CRITICAL: 0xD92D20,
    Priority.HIGH: 0xF79009,
    Priority.MEDIUM: 0x2E90FA,
    Priority.LOW: 0x667085,
}
TIMEOUT_SECONDS = 10


class WebhookError(Exception):
    """Delivery failed. The message is safe to show: it never contains the URL."""


class WebhookRateLimited(WebhookError):
    """The platform asked us to slow down (HTTP 429); retry after `retry_after` seconds."""

    def __init__(self, retry_after: float) -> None:
        super().__init__("HTTP 429")
        self.retry_after = retry_after


def _retry_after(exc: HTTPError) -> float:
    """Seconds to wait from Retry-After or Discord's JSON body (1-3600, default 30)."""
    seconds: float | None = None
    try:
        seconds = float(exc.headers.get("Retry-After", ""))
    except (TypeError, ValueError):
        try:
            seconds = float(json.loads(exc.read().decode() or "{}").get("retry_after"))
        except (TypeError, ValueError, AttributeError, OSError):
            seconds = None
    return min(3600.0, max(1.0, seconds if seconds is not None else 30.0))


def validate_webhook_url(kind: str, url: str) -> None:
    """Accept only HTTPS webhook endpoints of the selected platform (prevents SSRF)."""
    rule = ALLOWED_HOSTS.get(kind)  # type: ignore[call-overload]
    if rule is None:
        raise ValueError("Choose Discord or Slack.")
    hosts, path_prefix = rule
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or parts.hostname not in hosts
        or parts.port not in (None, 443)
        or parts.username
        or parts.password
        or not parts.path.startswith(path_prefix)
    ):
        label = "Discord" if kind == AlertChannel.Kind.DISCORD else "Slack"
        raise ValueError(f"Paste the HTTPS webhook URL that {label} gave you.")


def webhook_hint(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.hostname}/…{url[-6:]}"


def _priority_label(priority: str) -> str:
    try:
        return str(Priority(priority).label)
    except ValueError:
        return "Not set"


def _summary(issue: Issue, event: str) -> dict[str, Any]:
    return {
        "event": event,
        "reference": issue.reference,
        "title": issue.title[:200],
        "priority": issue.priority,
        "link": f"{settings.PORTAL_BASE_URL}/issues/{issue.pk}",
    }


def discord_message(summary: dict[str, Any]) -> dict[str, Any]:
    heading = EVENTS.get(summary["event"], summary["event"])
    return {
        "username": "DataSoft Portal",
        # Titles are user text: never let them ping @everyone, roles or users.
        "allowed_mentions": {"parse": []},
        "embeds": [
            {
                "author": {"name": heading},
                "title": f"{summary['reference']} · {summary['title']}"[:256],
                "url": summary["link"],
                "color": PRIORITY_COLOURS.get(summary["priority"], 0x667085),
                "fields": (
                    [
                        {
                            "name": "Priority",
                            "value": _priority_label(summary["priority"]),
                            "inline": True,
                        }
                    ]
                    if summary["priority"]
                    else []
                ),
            }
        ],
    }


def _slack_escape(value: str) -> str:
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def slack_message(summary: dict[str, Any]) -> dict[str, Any]:
    heading = EVENTS.get(summary["event"], summary["event"])
    title = _slack_escape(f"{summary['reference']} · {summary['title']}")
    priority = f" · Priority: {_priority_label(summary['priority'])}" if summary["priority"] else ""
    return {
        "text": f"*{heading}*: <{summary['link']}|{title}>{priority}",
        "unfurl_links": False,
    }


def render(kind: str, summary: dict[str, Any]) -> dict[str, Any]:
    if kind == AlertChannel.Kind.SLACK:
        return slack_message(summary)
    return discord_message(summary)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def post_webhook(url: str, body: dict[str, Any]) -> None:
    """POST JSON to a validated webhook URL; raise WebhookError without the URL."""
    request = Request(
        url,
        data=json.dumps(body).encode(),
        headers={
            "Content-Type": "application/json",
            # Discord's edge rejects the default Python user agent.
            "User-Agent": "DataSoftPortalAlerts/1.0",
        },
        method="POST",
    )
    try:
        with build_opener(_NoRedirect).open(request, timeout=TIMEOUT_SECONDS) as response:
            if response.status >= 300:
                raise WebhookError(f"HTTP {response.status}")
    except HTTPError as exc:
        if exc.code == 429:
            raise WebhookRateLimited(_retry_after(exc)) from None
        raise WebhookError(f"HTTP {exc.code}") from None
    except (URLError, TimeoutError, OSError) as exc:
        raise WebhookError(type(exc).__name__) from None


def send_test(channel: AlertChannel) -> None:
    summary = {
        "event": "test",
        "reference": "TEST",
        "title": "Test message from the DataSoft portal",
        "priority": Priority.LOW,
        "link": f"{settings.PORTAL_BASE_URL}/admin/alerts",
    }
    post_webhook(channel.webhook_url, render(channel.kind, summary))


def _channels_for(event: str) -> list[AlertChannel]:
    return [
        channel
        for channel in AlertChannel.objects.filter(is_active=True)
        if isinstance(channel.events, list) and event in channel.events
    ]


def queue_alert(issue: Issue, event: str, key: str) -> int:
    """Add one outbox row per active channel subscribed to `event`; idempotent by key."""
    if issue.status == IssueStatus.DRAFT:
        return 0
    created = 0
    now = timezone.now()
    summary = _summary(issue, event)
    for channel in _channels_for(event):
        _, was_created = OutboxMessage.objects.get_or_create(
            idempotency_key=f"alert:{channel.pk}:{key}",
            defaults={
                "channel": OutboxMessage.Channel.WEBHOOK,
                "alert_channel": channel,
                "payload": {"kind": channel.kind, "body": render(channel.kind, summary)},
                "next_attempt_at": now,
            },
        )
        created += was_created
    if created:
        transaction.on_commit(dispatch_soon)
    return created


def queue_issue_event_alerts(event: IssueEvent) -> int:
    if event.kind == "SUBMITTED":
        return queue_alert(event.issue, CREATED, f"event:{event.pk}")
    if event.kind in ESCALATION_KINDS:
        return queue_alert(event.issue, ESCALATED, f"event:{event.pk}")
    return 0


def _breaches(today: Any, earliest: Any) -> list[tuple[Issue, str]]:
    from domains.products.models import ResponseDuePeriod
    from domains.reports.selectors import response_due_date

    periods = dict(ResponseDuePeriod.objects.values_list("priority", "days"))
    found: list[tuple[Issue, str]] = []
    rows = Issue.objects.filter(
        Q(status=IssueStatus.SUBMITTED, submitted_at__isnull=False)
        | Q(
            tentative_delivery_date__lt=today,
            tentative_delivery_date__gte=earliest - timedelta(days=1),
            actual_delivery_at__isnull=True,
            status__in=[IssueStatus.ACCEPTED, IssueStatus.PENDING, IssueStatus.IN_PROGRESS],
        )
    ).order_by("id")
    for issue in rows.iterator():
        if issue.status == IssueStatus.SUBMITTED and issue.submitted_at is not None:
            due = response_due_date(issue, periods)
            # Due dates use the UTC calendar day of submission; allow one day of slack.
            if due < today and due >= earliest - timedelta(days=1):
                found.append((issue, f"sla-response:{issue.pk}:{issue.submitted_at.isoformat()}"))
        elif issue.tentative_delivery_date is not None:
            found.append(
                (issue, f"sla-delivery:{issue.pk}:{issue.tentative_delivery_date.isoformat()}")
            )
    return found


def digest_summary(references: list[str], total: int) -> dict[str, Any]:
    shown = ", ".join(references[:5])
    more = f" and {total - 5} more" if total > 5 else ""
    return {
        "event": SLA_BREACHED,
        "reference": f"{total} requests",
        "title": f"breached their SLA: {shown}{more}",
        "priority": "",
        "link": f"{settings.PORTAL_BASE_URL}/",
    }


def queue_sla_breach_alerts() -> int:
    """Queue alerts for new SLA breaches: a missed response due date or delivery date.

    Only breaches that began within SLA_ALERT_LOOKBACK_DAYS (default 2) are considered;
    older ones are already on the dashboard's overdue list. When one run finds more than
    SLA_ALERT_MAX_INDIVIDUAL (default 5) new breaches for a channel, it posts one summary
    message instead of one message per request, and records the rest as summarised.
    Returns the number of outbox messages queued for sending.
    """
    channels = _channels_for(SLA_BREACHED)
    if not channels:
        return 0
    today = timezone.localdate()
    lookback = max(1, int(getattr(settings, "SLA_ALERT_LOOKBACK_DAYS", 2)))
    limit = max(1, int(getattr(settings, "SLA_ALERT_MAX_INDIVIDUAL", 5)))
    breaches = _breaches(today, today - timedelta(days=lookback))
    if not breaches:
        return 0
    queued = 0
    now = timezone.now()
    for channel in channels:
        keys = {f"alert:{channel.pk}:{key}": (issue, key) for issue, key in breaches}
        existing = set(
            OutboxMessage.objects.filter(idempotency_key__in=list(keys)).values_list(
                "idempotency_key", flat=True
            )
        )
        pending = [(full, *keys[full]) for full in keys if full not in existing]
        if not pending:
            continue
        with transaction.atomic():
            if len(pending) <= limit:
                for full, issue, _key in pending:
                    body = render(channel.kind, _summary(issue, SLA_BREACHED))
                    _, created = OutboxMessage.objects.get_or_create(
                        idempotency_key=full,
                        defaults={
                            "channel": OutboxMessage.Channel.WEBHOOK,
                            "alert_channel": channel,
                            "payload": {"kind": channel.kind, "body": body},
                            "next_attempt_at": now,
                        },
                    )
                    queued += created
            else:
                references = [issue.reference or f"#{issue.pk}" for _full, issue, _key in pending]
                digest_key = f"alert:{channel.pk}:sla-digest:{now.isoformat()}"
                body = render(channel.kind, digest_summary(references, len(pending)))
                OutboxMessage.objects.create(
                    idempotency_key=digest_key,
                    channel=OutboxMessage.Channel.WEBHOOK,
                    alert_channel=channel,
                    payload={"kind": channel.kind, "body": body},
                    next_attempt_at=now,
                )
                # Each breach is delivered through the summary; record it so it is never
                # posted again on its own.
                OutboxMessage.objects.bulk_create(
                    [
                        OutboxMessage(
                            idempotency_key=full,
                            channel=OutboxMessage.Channel.WEBHOOK,
                            alert_channel=channel,
                            payload={"summarised_in": digest_key},
                            status=OutboxMessage.Status.SENT,
                            next_attempt_at=now,
                        )
                        for full, _issue, _key in pending
                    ],
                    ignore_conflicts=True,
                )
                queued += 1
            transaction.on_commit(dispatch_soon)
    return queued


def dispatch_soon() -> None:
    """Deliver new alerts promptly in the background; the outbox worker retries failures."""
    if not getattr(settings, "ALERT_WEBHOOKS_IMMEDIATE", True):
        return

    def run() -> None:
        from .worker import process_due_webhooks

        try:
            process_due_webhooks(limit=20)
        except Exception as exc:  # pragma: no cover - background best effort
            logger.warning("Immediate alert delivery failed (%s)", type(exc).__name__)
        finally:
            close_old_connections()

    threading.Thread(target=run, name="alert-dispatch", daemon=True).start()


def retry_delay(attempts: int) -> timedelta:
    return timedelta(seconds=min(3600, 30 * 2 ** min(attempts - 1, 10)))
