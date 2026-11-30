"""Read-only tenant-scoped report queries."""

from datetime import date, datetime, timedelta

from django.db.models import Count, Prefetch, Q, QuerySet
from django.db.models.functions import TruncMonth
from django.utils import timezone

from domains.issues.models import Issue, IssueEvent, IssueStatus, Priority
from domains.products.models import ResponseDuePeriod
from domains.search.models import IssueLabelSelection, SuggestionFeedback
from domains.tenants.models import OrganizationKind
from domains.tenants.selectors import authorized_rows, portal_organization


def is_overdue(issue: Issue) -> bool:
    if (
        issue.tentative_delivery_date
        and issue.tentative_delivery_date < timezone.localdate()
        and issue.actual_delivery_at is None
    ):
        return True
    if issue.status != IssueStatus.SUBMITTED:
        return False
    return response_due_date(issue) < timezone.localdate()


def response_due_date(issue: Issue, periods: dict[str, int] | None = None) -> date:
    configured: dict[str, int] = (
        periods
        if periods is not None
        else dict(ResponseDuePeriod.objects.values_list("priority", "days"))
    )
    defaults: dict[str, int] = {
        str(Priority.LOW): 10,
        str(Priority.MEDIUM): 5,
        str(Priority.HIGH): 3,
        str(Priority.CRITICAL): 1,
    }
    priority = str(issue.priority)
    return (issue.submitted_at or issue.created_at).date() + timedelta(
        days=configured.get(priority, defaults.get(priority, 5))
    )


def overdue_rows(rows: QuerySet[Issue]) -> QuerySet[Issue]:
    today = timezone.localdate()
    configured: dict[str, int] = dict(ResponseDuePeriod.objects.values_list("priority", "days"))
    defaults: dict[str, int] = {
        str(Priority.LOW): 10,
        str(Priority.MEDIUM): 5,
        str(Priority.HIGH): 3,
        str(Priority.CRITICAL): 1,
    }
    response_q = Q()
    for priority, days in {**defaults, **configured}.items():
        response_q |= Q(
            priority=priority,
            status=IssueStatus.SUBMITTED,
            submitted_at__isnull=False,
            submitted_at__date__lt=today - timedelta(days=days),
        )
        response_q |= Q(
            priority=priority,
            status=IssueStatus.SUBMITTED,
            submitted_at__isnull=True,
            created_at__date__lt=today - timedelta(days=days),
        )
    return rows.filter(
        Q(tentative_delivery_date__lt=today, actual_delivery_at__isnull=True) | response_q
    )


def scoped_issues(user, *, include_drafts: bool = False) -> QuerySet[Issue]:
    rows = Issue.objects.select_related("organization", "created_by__account")
    rows = authorized_rows(user, rows, allow_datasoft=True)
    organization = portal_organization(user)
    if organization is None:
        return rows.none()
    if organization.kind == OrganizationKind.DATASOFT or not include_drafts:
        rows = rows.exclude(status=IssueStatus.DRAFT)
    else:
        rows = rows.filter(~Q(status=IssueStatus.DRAFT) | Q(created_by=user))
    return rows


def report_rows(
    user,
    *,
    start: date,
    end: date,
    status: str = "",
    bank: int | None = None,
    overdue: bool = False,
) -> QuerySet[Issue]:
    rows = scoped_issues(user).filter(created_at__date__gte=start, created_at__date__lte=end)
    organization = portal_organization(user)
    if bank is not None and organization and organization.kind == OrganizationKind.DATASOFT:
        rows = rows.filter(organization_id=bank)
    if status:
        rows = rows.filter(status=status)
    if overdue:
        rows = overdue_rows(rows)
    return rows.order_by("-created_at", "-pk")


def detailed_rows(rows: QuerySet[Issue]) -> list[dict]:
    def officer_name(issue: Issue) -> str:
        account = getattr(issue.created_by, "account", None)
        return (account.full_name if account else "") or issue.created_by.username

    return [
        {
            "id": issue.pk,
            "reference_id": issue.reference or "",
            "bank": issue.organization.name,
            "issue_officer": officer_name(issue),
            "title": issue.title,
            "issue_detail": issue.description,
            "status": issue.status,
            "creation_date": timezone.localtime(issue.created_at).date().isoformat(),
            "submission_date": (
                timezone.localtime(issue.submitted_at).date().isoformat()
                if issue.submitted_at
                else None
            ),
            "tentative_delivery_date": (
                issue.tentative_delivery_date.isoformat()
                if issue.tentative_delivery_date
                else "later"
                if issue.tentative_delivery_later
                else None
            ),
            "actual_delivery_date": (
                timezone.localtime(issue.actual_delivery_at).date().isoformat()
                if issue.actual_delivery_at
                else None
            ),
            "last_status_update_date": (
                timezone.localtime(issue.last_status_at).date().isoformat()
                if issue.last_status_at
                else None
            ),
            "closure_date": (
                timezone.localtime(issue.closed_at).date().isoformat() if issue.closed_at else None
            ),
            "is_overdue": is_overdue(issue),
            "response_due_date": response_due_date(issue).isoformat(),
        }
        for issue in rows
    ]


def summary_rows(rows: QuerySet[Issue], *, staff: bool) -> dict:
    by_status = {
        row["status"]: row["count"]
        for row in rows.order_by().values("status").annotate(count=Count("pk"))
    }
    by_month = {
        timezone.localtime(row["month"]).strftime("%Y-%m"): row["count"]
        for row in rows.order_by()
        .annotate(month=TruncMonth("created_at"))
        .values("month")
        .annotate(count=Count("pk"))
    }
    by_bank = (
        {
            row["organization__name"]: row["count"]
            for row in rows.order_by().values("organization__name").annotate(count=Count("pk"))
        }
        if staff
        else {}
    )
    result = {
        "total": rows.count(),
        "by_status": by_status,
        "by_month": by_month,
        "reopened_count": rows.filter(events__kind="REOPENED").distinct().count(),
        "recurring_count": rows.filter(recurring_of__isnull=False).count(),
    }
    if staff:
        result["by_bank"] = by_bank
    return result


def dashboard_counts(user) -> dict:
    organization = portal_organization(user)
    staff = bool(organization and organization.kind == OrganizationKind.DATASOFT)
    issues = scoped_issues(user, include_drafts=True)
    counts = {status: 0 for status in IssueStatus.values}
    counts.update(
        {
            row["status"]: row["count"]
            for row in issues.order_by().values("status").annotate(count=Count("pk"))
        }
    )
    result = {"total": sum(counts.values()), "by_status": counts}
    if staff:
        result["pending_intake"] = counts[IssueStatus.SUBMITTED]
        result["recent_deliveries"] = issues.filter(
            actual_delivery_at__gte=timezone.now() - timedelta(days=30)
        ).count()
        result["overdue"] = overdue_rows(issues).count()
        result["by_bank"] = {
            row["organization__name"]: row["count"]
            for row in issues.order_by().values("organization__name").annotate(count=Count("pk"))
        }
    return result


def analytics_rows(
    user,
    *,
    start: date,
    end: date,
    bank: int | None = None,
    product: int | None = None,
    request_type: str = "",
) -> dict:
    """Build tenant-scoped service desk and Kanban metrics for a bounded date window."""
    organization = portal_organization(user)
    staff = bool(organization and organization.kind == OrganizationKind.DATASOFT)
    issues = scoped_issues(user).filter(created_at__date__lte=end)
    if staff and bank is not None:
        issues = issues.filter(organization_id=bank)
    if product is not None:
        issues = issues.filter(product_id=product)
    if request_type:
        issues = issues.filter(request_type=request_type)
    events = Prefetch(
        "events",
        queryset=IssueEvent.objects.only(
            "issue_id", "kind", "from_status", "to_status", "created_at", "details"
        ).order_by("created_at", "id"),
    )
    issues = (
        issues.select_related("organization", "assignee", "product")
        .defer("description")
        .prefetch_related(events, "label_selection__label")
    )
    issue_list = list(issues)
    due_periods: dict[str, int] = dict(ResponseDuePeriod.objects.values_list("priority", "days"))
    today = timezone.localdate()
    snapshot_date = min(end, today)
    by_status: dict[str, int] = {}
    by_type: dict[str, int] = {}
    by_priority: dict[str, int] = {}
    by_product: dict[str, int] = {}
    by_label: dict[str, int] = {}
    by_bank: dict[str, int] = {}
    workload: dict[str, int] = {}
    created: dict[str, int] = {}
    closed: dict[str, int] = {}
    weekly_throughput: dict[str, int] = {}
    times_response: list[float] = []
    times_resolution: list[float] = []
    per_priority: dict[str, list[float]] = {}
    per_type: dict[str, list[float]] = {}
    resolution_priority: dict[str, list[float]] = {}
    resolution_type: dict[str, list[float]] = {}
    cycle: list[dict] = []
    delivery_met = delivery_late = response_met = response_breached = 0
    closed_requests: set[int] = set()
    reopened_requests: set[int] = set()
    reopened_from_closed_cohort: set[int] = set()
    verified = verification_failed = 0
    status_events: dict[int, list[tuple[date, str]]] = {}
    aging: list[dict] = []
    open_statuses = {
        IssueStatus.SUBMITTED,
        IssueStatus.ACCEPTED,
        IssueStatus.PENDING,
        IssueStatus.IN_PROGRESS,
        IssueStatus.AWAITING_VERIFICATION,
        IssueStatus.VERIFIED,
    }

    def in_window(timestamp: datetime | None) -> bool:
        return timestamp is not None and start <= timezone.localdate(timestamp) <= end

    for issue in issue_list:
        created_day = timezone.localdate(issue.created_at)
        current_status = issue.status
        status_since = issue.last_status_at or issue.updated_at
        if snapshot_date < today:
            current_status = IssueStatus.DRAFT
            status_since = issue.created_at
            for event in issue.events.all():
                if timezone.localdate(event.created_at) > snapshot_date:
                    break
                if event.from_status != event.to_status and event.to_status in IssueStatus.values:
                    current_status = event.to_status
                    status_since = event.created_at
            if not issue.events.all():
                legacy_updated = issue.last_status_at or issue.closed_at or issue.created_at
                if issue.submitted_at and timezone.localdate(issue.submitted_at) <= snapshot_date:
                    current_status = IssueStatus.SUBMITTED
                    status_since = issue.submitted_at
                if timezone.localdate(legacy_updated) <= snapshot_date:
                    current_status = issue.status
                    status_since = legacy_updated
        if staff and issue.assignee and current_status in open_statuses:
            name = issue.assignee.get_username()
            workload[name] = workload.get(name, 0) + 1
        if (
            start <= created_day <= end
            or in_window(issue.closed_at)
            or any(in_window(event.created_at) for event in issue.events.all())
        ):
            by_status[current_status] = by_status.get(current_status, 0) + 1
            if issue.request_type:
                by_type[issue.request_type] = by_type.get(issue.request_type, 0) + 1
            if issue.priority:
                by_priority[issue.priority] = by_priority.get(issue.priority, 0) + 1
            if issue.product:
                by_product[issue.product.name] = by_product.get(issue.product.name, 0) + 1
            if staff:
                by_bank[issue.organization.name] = by_bank.get(issue.organization.name, 0) + 1
            try:
                label = issue.label_selection.label
            except IssueLabelSelection.DoesNotExist:
                label = None
            if label:
                by_label[label.name] = by_label.get(label.name, 0) + 1
        created_week = (created_day - timedelta(days=created_day.weekday())).isoformat()
        if start <= created_day:
            created[created_week] = created.get(created_week, 0) + 1
        status_events[issue.pk] = [(created_day, IssueStatus.DRAFT)]
        if not issue.events.all():
            if issue.submitted_at:
                status_events[issue.pk].append(
                    (
                        max(created_day, timezone.localdate(issue.submitted_at)),
                        IssueStatus.SUBMITTED,
                    )
                )
            legacy_updated = issue.last_status_at or issue.closed_at or issue.created_at
            legacy_day = max(created_day, timezone.localdate(legacy_updated))
            if issue.submitted_at:
                legacy_day = max(legacy_day, timezone.localdate(issue.submitted_at))
            status_events[issue.pk].append((legacy_day, issue.status))
        close_event_seen = False
        delivery_event_seen = False
        tentative_date = next(
            (
                event.details["tentative_delivery_date"]
                for event in issue.events.all()
                if event.kind == "ACCEPTED" and "tentative_delivery_date" in event.details
            ),
            next(
                (
                    event.details["from_date"]
                    for event in issue.events.all()
                    if event.kind == "TENTATIVE_DATE_REVISED" and "from_date" in event.details
                ),
                issue.tentative_delivery_date.isoformat()
                if issue.tentative_delivery_date
                else None,
            ),
        )
        for event in issue.events.all():
            day = timezone.localtime(event.created_at).date()
            if day >= created_day and event.to_status in IssueStatus.values:
                status_events[issue.pk].append((day, event.to_status))
            if event.kind == "CLOSED":
                close_event_seen = True
            if event.kind == "TENTATIVE_DATE_REVISED" and "to_date" in event.details:
                tentative_date = event.details["to_date"]
            if event.kind == "DELIVERED":
                delivery_event_seen = True
                if start <= day <= end and tentative_date:
                    if day.isoformat() <= tentative_date:
                        delivery_met += 1
                    else:
                        delivery_late += 1
            if not start <= day <= end:
                continue
            if event.kind == "CLOSED":
                closed_requests.add(issue.pk)
                closed_week = (day - timedelta(days=day.weekday())).isoformat()
                closed[closed_week] = closed.get(closed_week, 0) + 1
                weekly_throughput[closed_week] = weekly_throughput.get(closed_week, 0) + 1
            if event.kind == "REOPENED" and event.from_status == IssueStatus.CLOSED:
                reopened_requests.add(issue.pk)
                if issue.pk in closed_requests:
                    reopened_from_closed_cohort.add(issue.pk)
            if event.kind == "VERIFIED":
                verified += 1
            if event.kind == "VERIFICATION_FAILED":
                verification_failed += 1
        event_times = {
            event.kind: event.created_at
            for event in issue.events.all()
            if timezone.localdate(event.created_at) <= end
        }
        if issue.closed_at and not close_event_seen:
            closed_day = timezone.localtime(issue.closed_at).date()
            status_events[issue.pk].append((closed_day, IssueStatus.CLOSED))
            if start <= closed_day <= end:
                closed_requests.add(issue.pk)
                closed_week = (closed_day - timedelta(days=closed_day.weekday())).isoformat()
                closed[closed_week] = closed.get(closed_week, 0) + 1
                weekly_throughput[closed_week] = weekly_throughput.get(closed_week, 0) + 1
        first_response = next(
            (
                event.created_at
                for event in issue.events.all()
                if event.kind in {"ACCEPTED", "REJECTED"}
            ),
            None,
        )
        if issue.submitted_at and first_response and in_window(first_response):
            hours = max(0.0, (first_response - issue.submitted_at).total_seconds() / 3600)
            times_response.append(hours)
            per_priority.setdefault(issue.priority or "Unspecified", []).append(hours)
            per_type.setdefault(issue.request_type or "Unspecified", []).append(hours)
            if response_due_date(issue, due_periods) >= timezone.localtime(first_response).date():
                response_met += 1
            else:
                response_breached += 1
        elif issue.submitted_at and current_status == IssueStatus.SUBMITTED:
            due = response_due_date(issue, due_periods)
            if due < snapshot_date:
                response_breached += 1
        if (
            not delivery_event_seen
            and issue.actual_delivery_at
            and issue.tentative_delivery_date
            and in_window(issue.actual_delivery_at)
        ):
            if timezone.localtime(issue.actual_delivery_at).date() <= issue.tentative_delivery_date:
                delivery_met += 1
            else:
                delivery_late += 1
        closure = event_times.get("CLOSED") or issue.closed_at
        if issue.submitted_at and closure and in_window(closure):
            hours = max(0.0, (closure - issue.submitted_at).total_seconds() / 3600)
            times_resolution.append(hours)
            resolution_priority.setdefault(issue.priority or "Unspecified", []).append(hours)
            resolution_type.setdefault(issue.request_type or "Unspecified", []).append(hours)
        started: datetime | None = None
        delivered: datetime | None = None
        if closure and in_window(closure):
            for event in issue.events.all():
                if event.created_at > closure:
                    break
                if event.kind == "REOPENED":
                    started = event.created_at
                    delivered = None
                elif (
                    started is None
                    and event.to_status == IssueStatus.IN_PROGRESS
                    and event.from_status != event.to_status
                ):
                    started = event.created_at
                if event.kind == "DELIVERED":
                    delivered = event.created_at
        if started and delivered and closure and in_window(closure) and delivered >= started:
            cycle.append(
                {
                    "id": issue.reference or str(issue.pk),
                    "cycle_days": round((delivered - started).total_seconds() / 86400, 2),
                }
            )
        if current_status in open_statuses:
            days = max(0, (snapshot_date - timezone.localdate(status_since)).days)
            aging.append(
                {"id": issue.reference or str(issue.pk), "status": current_status, "days": days}
            )

    def stats(values: list[float]) -> dict:
        ordered = sorted(values)

        def quantile(q: float) -> float:
            if not ordered:
                return 0.0
            pos = (len(ordered) - 1) * q
            low = int(pos)
            high = min(low + 1, len(ordered) - 1)
            return round(ordered[low] + (ordered[high] - ordered[low]) * (pos - low), 2)

        return {
            "median": quantile(0.5),
            "p90": quantile(0.9),
            "average": round(sum(ordered) / len(ordered), 2) if ordered else 0.0,
        }

    deltas: dict[date, dict[str, int]] = {}
    for issue in issue_list:
        transitions = sorted(status_events[issue.pk], key=lambda pair: pair[0])
        previous: str | None = None
        for transition_day, state in transitions:
            if transition_day >= start:
                break
            previous = state
        if previous is not None:
            initial = deltas.setdefault(start, {})
            initial[previous] = initial.get(previous, 0) + 1
        for transition_day, state in transitions:
            if transition_day > end:
                break
            if transition_day < start:
                continue
            changes = deltas.setdefault(transition_day, {})
            if previous is not None:
                changes[previous] = changes.get(previous, 0) - 1
            changes[state] = changes.get(state, 0) + 1
            previous = state

    by_day_status: dict[str, dict[str, int]] = {}
    totals = dict.fromkeys(IssueStatus.values, 0)
    cursor = start
    while cursor <= snapshot_date:
        for state, delta in deltas.get(cursor, {}).items():
            totals[state] += delta
        by_day_status[cursor.isoformat()] = totals.copy()
        cursor += timedelta(days=1)
    for status in IssueStatus.values:
        values = [row["days"] for row in aging if row["status"] == status]
        ordered = sorted(values)
        threshold = 0.0
        if ordered:
            position = (len(ordered) - 1) * 0.85
            lower = int(position)
            threshold = ordered[lower] + (
                ordered[min(lower + 1, len(ordered) - 1)] - ordered[lower]
            ) * (position - lower)
        for row in aging:
            if row["status"] == status:
                row["above_85th_percentile"] = row["days"] > threshold

    total_closed = len(closed_requests)
    total_reopened = len(reopened_requests)
    reopened_after_in_window_closure = len(reopened_from_closed_cohort)
    weekly_backlog: dict[str, int] = {}
    for day_key, counts in by_day_status.items():
        snapshot_day = date.fromisoformat(day_key)
        week_key = (snapshot_day - timedelta(days=snapshot_day.weekday())).isoformat()
        weekly_backlog[week_key] = sum(counts[status] for status in open_statuses)
    flow_rows = []
    weeks = sorted(weekly_backlog) if issue_list else []
    for period in weeks:
        flow_rows.append(
            {
                "period": period,
                "created": created.get(period, 0),
                "closed": closed.get(period, 0),
                "open_backlog": weekly_backlog.get(period, 0),
            }
        )
    result: dict = {
        "kpis": {
            "open_backlog": len(aging),
            "median_first_response_hours": stats(times_response)["median"],
            "median_resolution_hours": stats(times_resolution)["median"],
            "on_time_delivery_percent": round(
                delivery_met * 100 / (delivery_met + delivery_late), 2
            )
            if delivery_met + delivery_late
            else 0.0,
            "reopen_rate_percent": round(reopened_after_in_window_closure * 100 / total_closed, 2)
            if total_closed
            else 0.0,
        },
        "created_vs_closed": flow_rows,
        "response_time": {
            "overall": stats(times_response),
            "by_priority": {key: stats(value) for key, value in per_priority.items()},
            "by_type": {key: stats(value) for key, value in per_type.items()},
        },
        "resolution_time": {
            "overall": stats(times_resolution),
            "by_priority": {key: stats(value) for key, value in resolution_priority.items()},
            "by_type": {key: stats(value) for key, value in resolution_type.items()},
        },
        "sla": {
            "response_met": response_met,
            "response_breached": response_breached,
            "delivery_on_time": delivery_met,
            "delivery_late": delivery_late,
        },
        "reopen_rate": {
            "reopened": total_reopened,
            "closed": total_closed,
            "reopened_from_closed_cohort": reopened_after_in_window_closure,
        },
        "verification_failed_rate": {
            "failed": verification_failed,
            "verified": verified,
            "percent": round(verification_failed * 100 / (verification_failed + verified), 2)
            if verification_failed + verified
            else 0.0,
        },
        "cumulative_flow": [{"period": day, **counts} for day, counts in by_day_status.items()],
        "cycle_time": cycle,
        "throughput": [{"period": week, "count": weekly_throughput.get(week, 0)} for week in weeks],
        "aging_wip": aging,
        "distributions": {
            "status": by_status,
            "type": by_type,
            "priority": by_priority,
            "label": by_label,
            "product": by_product,
        },
        "workload": workload if staff else None,
        "suggestion_acceptance": None,
    }
    if staff:
        result["distributions"]["bank"] = by_bank
        feedback = SuggestionFeedback.objects.filter(
            organization__kind=OrganizationKind.BANK,
            created_at__date__gte=start,
            created_at__date__lte=end,
        )
        if bank is not None:
            feedback = feedback.filter(organization_id=bank)
        if product is not None:
            feedback = feedback.filter(issue__product_id=product)
        if request_type:
            feedback = feedback.filter(issue__request_type=request_type)
        feedback_counts = list(feedback.values("kind", "accepted").annotate(count=Count("pk")))
        result["suggestion_acceptance"] = {
            kind: {
                "accepted": sum(
                    row["count"]
                    for row in feedback_counts
                    if row["kind"] == kind and row["accepted"]
                ),
                "rejected": sum(
                    row["count"]
                    for row in feedback_counts
                    if row["kind"] == kind and not row["accepted"]
                ),
                "rate_percent": round(
                    100
                    * sum(
                        row["count"]
                        for row in feedback_counts
                        if row["kind"] == kind and row["accepted"]
                    )
                    / sum(row["count"] for row in feedback_counts if row["kind"] == kind),
                    2,
                )
                if sum(row["count"] for row in feedback_counts if row["kind"] == kind)
                else 0.0,
            }
            for kind in ("duplicate", "label")
        }
    else:
        result.pop("workload")
        result.pop("suggestion_acceptance")
    return result
