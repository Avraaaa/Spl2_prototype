from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db.models import F
from django.utils import timezone

from domains.accounts.roles import BANK_ROLES, DATASOFT_ROLES
from domains.issues.models import Issue, IssueStatus
from domains.notifications.services import notify
from domains.sla.clock import calculate_sla
from domains.sla.models import SlaPolicy


class Command(BaseCommand):
    help = "Send idempotent at-risk and breached SLA alerts."

    def handle(self, *args, **options):
        now = timezone.now()
        created = 0
        issues = Issue.objects.exclude(
            status__in=[
                IssueStatus.DRAFT,
                IssueStatus.REJECTED,
                IssueStatus.VERIFIED,
                IssueStatus.CLOSED,
            ]
        ).select_related("organization")
        for issue in issues.iterator():
            snapshot = calculate_sla(issue, SlaPolicy.for_issue(issue), now=now)
            for target in ("response", "resolution"):
                state = snapshot[target]["state"]
                if state not in {"AT_RISK", "BREACHED"} or snapshot[target].get("completed"):
                    continue
                users = User.objects.filter(
                    is_active=True,
                    account__organization__is_active=True,
                    memberships__organization__is_active=True,
                )
                bank_users = users.filter(
                    account__organization=issue.organization,
                    memberships__organization=issue.organization,
                    memberships__role__in=BANK_ROLES,
                ).distinct()
                staff_users = users.filter(
                    account__organization__kind="DATASOFT",
                    memberships__organization=F("account__organization"),
                    memberships__role__in=DATASOFT_ROLES,
                ).distinct()
                recipients = list(staff_users)
                recipients.extend(bank_users)
                key = f"sla:{issue.pk}:{target}:{state}"
                for user in recipients:
                    created += notify(
                        issue=issue,
                        recipient=user,
                        kind=f"SLA_{state}",
                        title=f"{issue.reference}: SLA {state.lower().replace('_', ' ')}",
                        body=f"The {target} target is {state.lower().replace('_', ' ')}.",
                        key=f"{key}:{user.pk}",
                    )
        self.stdout.write(str(created))
