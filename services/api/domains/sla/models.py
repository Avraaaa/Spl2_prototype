from django.db import models

from domains.issues.models import Issue, Priority
from domains.tenants.models import Organization


class SlaPolicy(models.Model):
    """Calendar-hour service targets; a bank override wins over the shared default."""

    organization = models.ForeignKey(
        Organization,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="sla_policies",
    )
    priority = models.CharField(max_length=10, choices=Priority.choices)
    first_response_hours = models.PositiveIntegerField()
    resolution_hours = models.PositiveIntegerField()
    at_risk_percent = models.PositiveSmallIntegerField(default=75)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "priority"],
                condition=models.Q(organization__isnull=False),
                name="unique_sla_org_priority",
            ),
            models.UniqueConstraint(
                fields=["priority"],
                condition=models.Q(organization__isnull=True),
                name="unique_sla_default_priority",
            ),
            models.CheckConstraint(
                condition=models.Q(at_risk_percent__gte=1, at_risk_percent__lte=99),
                name="sla_at_risk_percent_range",
            ),
        ]
        ordering = ["priority", "organization_id"]

    @classmethod
    def for_issue(cls, issue: Issue):
        specific = cls.objects.filter(
            organization_id=issue.organization_id, priority=issue.priority, is_active=True
        ).first()
        return (
            specific
            or cls.objects.filter(
                organization__isnull=True, priority=issue.priority, is_active=True
            ).first()
        )
