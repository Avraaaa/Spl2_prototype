"""SLA clocks use elapsed calendar hours (24 hours/day), not business hours."""

from datetime import datetime

from django.contrib.auth.models import User
from django.core.exceptions import ObjectDoesNotExist

from domains.accounts.roles import DATASOFT_ROLES
from domains.issues.models import Issue, IssueStatus

PAUSED_STATUSES = {
    IssueStatus.AWAITING_VERIFICATION,
    "AWAITING_BANK_INFO",
    "AWAITING_BANK_INFORMATION",
}
RESOLUTION_STATUSES = {
    IssueStatus.AWAITING_VERIFICATION,
    IssueStatus.VERIFIED,
    IssueStatus.CLOSED,
}
NON_RESOLVED_TERMINAL_STATUSES = {IssueStatus.REJECTED}


def _staff(user: User, staff_user_ids: set[int] | None = None) -> bool:
    if staff_user_ids is not None:
        return user.pk in staff_user_ids
    try:
        return (
            user.account.organization.kind == "DATASOFT"
            and user.memberships.filter(
                organization=user.account.organization, role__in=DATASOFT_ROLES
            ).exists()
        )
    except (AttributeError, ObjectDoesNotExist):
        return False


def _elapsed(
    issue: Issue,
    end: datetime,
    *,
    until_response: bool,
    staff_user_ids: set[int] | None = None,
) -> tuple[float, datetime | None]:
    start = issue.submitted_at
    if start is None:
        return 0.0, None
    events = sorted(
        (event for event in issue.events.all() if event.created_at >= start),
        key=lambda event: (event.created_at, event.id),
    )
    response_at = None
    if until_response:
        comments = (
            comment for comment in issue.comments.all() if start <= comment.created_at <= end
        )
        responses = [
            comment.created_at for comment in comments if _staff(comment.author, staff_user_ids)
        ]
        responses.extend(
            event.created_at
            for event in events
            if event.created_at <= end
            and event.from_status != event.to_status
            and _staff(event.actor, staff_user_ids)
        )
        if responses:
            response_at = min(responses)
            end = response_at
        elif issue.status in {IssueStatus.VERIFIED, IssueStatus.CLOSED}:
            response_at = min(issue.updated_at, end)
            end = response_at

    resolved_at = None
    if not until_response:
        resolved_at = next(
            (
                event.created_at
                for event in events
                if event.created_at <= end and event.to_status in RESOLUTION_STATUSES
            ),
            issue.actual_delivery_at
            if issue.actual_delivery_at and issue.actual_delivery_at <= end
            else None,
        )
        if issue.status in NON_RESOLVED_TERMINAL_STATUSES:
            resolved_at = None
        if issue.status == IssueStatus.CLOSED and resolved_at is None:
            resolved_at = issue.updated_at
        if issue.status == IssueStatus.VERIFIED and resolved_at is None:
            resolved_at = issue.actual_delivery_at
        end = min(end, resolved_at) if resolved_at else end
    cursor = start
    paused = False
    elapsed_seconds = 0.0
    for event in events:
        if event.created_at > end:
            break
        before_paused = event.from_status in PAUSED_STATUSES
        after_paused = event.to_status in PAUSED_STATUSES
        if not before_paused and after_paused:
            elapsed_seconds += max(0.0, (event.created_at - cursor).total_seconds())
            paused = True
        elif before_paused and not after_paused:
            cursor = event.created_at
            paused = False
    if not paused:
        elapsed_seconds += max(0.0, (end - cursor).total_seconds())
    return elapsed_seconds / 3600, response_at if until_response else resolved_at


def _target(hours: int, elapsed: float, completed_at: datetime | None, risk: int):
    if completed_at:
        state = "MET" if elapsed <= hours else "BREACHED"
        remaining = hours - elapsed
    else:
        remaining = hours - elapsed
        state = (
            "BREACHED"
            if remaining <= 0
            else "AT_RISK"
            if elapsed >= hours * risk / 100
            else "ON_TRACK"
        )
    return {
        "state": state,
        "elapsed_hours": round(elapsed, 2),
        "remaining_hours": round(remaining, 2),
        "completed": completed_at is not None,
    }


def calculate_sla(
    issue: Issue,
    policy,
    *,
    now: datetime,
    staff_user_ids: set[int] | None = None,
):
    if issue.status == IssueStatus.DRAFT or issue.submitted_at is None:
        return {
            "issue_id": issue.pk,
            "response": {"state": "NOT_APPLICABLE"},
            "resolution": {"state": "NOT_APPLICABLE"},
        }
    # A rejected request is terminal and has no remaining SLA obligations. In
    # particular, do not report a missed first response after rejection.
    response_elapsed, response_at = _elapsed(
        issue, now, until_response=True, staff_user_ids=staff_user_ids
    )
    if issue.status in NON_RESOLVED_TERMINAL_STATUSES:
        response = (
            _target(
                policy.first_response_hours,
                response_elapsed,
                response_at,
                policy.at_risk_percent,
            )
            if policy is not None and response_at is not None
            else {"state": "NOT_APPLICABLE"}
        )
        return {
            "issue_id": issue.pk,
            "response": response,
            "resolution": {"state": "NOT_APPLICABLE"},
        }
    resolution_elapsed, resolved_at = _elapsed(
        issue, now, until_response=False, staff_user_ids=staff_user_ids
    )
    if policy is None:
        return {
            "issue_id": issue.pk,
            "response": {"state": "NOT_APPLICABLE"},
            "resolution": {"state": "NOT_APPLICABLE"},
        }
    response = _target(
        policy.first_response_hours, response_elapsed, response_at, policy.at_risk_percent
    )
    resolution = _target(
        policy.resolution_hours, resolution_elapsed, resolved_at, policy.at_risk_percent
    )
    if issue.status in PAUSED_STATUSES:
        if not response.get("completed"):
            response["paused"] = True
        if not resolution.get("completed"):
            resolution["paused"] = True
    return {
        "issue_id": issue.pk,
        "response": response,
        "resolution": resolution,
    }
