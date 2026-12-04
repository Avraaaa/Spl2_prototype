from typing import Any

from django.conf import settings
from django.db import models
from pgvector.django import VectorField

from domains.products.models import Module, Product
from domains.tenants.models import Organization


class RequestType(models.TextChoices):
    BUG = "BUG", "Bug"
    CHANGE = "CHANGE", "Change"
    FEATURE = "FEATURE", "Feature"
    SUPPORT = "SUPPORT", "Support"


class Priority(models.TextChoices):
    LOW = "LOW", "Low"
    MEDIUM = "MEDIUM", "Medium"
    HIGH = "HIGH", "High"
    CRITICAL = "CRITICAL", "Critical"


class IssueStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    SUBMITTED = "SUBMITTED", "Submitted"
    ACCEPTED = "ACCEPTED", "Accepted"
    REJECTED = "REJECTED", "Rejected"
    PENDING = "PENDING", "Pending"
    IN_PROGRESS = "IN_PROGRESS", "In progress"
    AWAITING_VERIFICATION = "AWAITING_VERIFICATION", "Awaiting client verification"
    VERIFIED = "VERIFIED", "Verified"
    CLOSED = "CLOSED", "Closed"


class WorkflowStage(models.Model):
    """Staff-managed sub-stage within one fixed lifecycle status."""

    status = models.CharField(max_length=24, choices=IssueStatus.choices)
    name = models.CharField(max_length=80)
    color = models.CharField(max_length=7, default="#64748B")
    position = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["status", "position", "id"]
        constraints = [
            models.UniqueConstraint(fields=["status", "name"], name="unique_stage_name_status"),
        ]


class Issue(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="issues")
    # The primary key comes from PostgreSQL's sequence; reference is assigned once after insert.
    reference = models.CharField(max_length=32, unique=True, null=True, blank=True)
    is_synthetic = models.BooleanField(default=False, db_index=True)
    synthetic_key = models.CharField(max_length=64, blank=True, db_index=True)
    title = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True)
    acceptance_criteria = models.TextField(blank=True)
    request_type = models.CharField(max_length=10, choices=RequestType.choices, blank=True)
    product = models.ForeignKey(Product, on_delete=models.PROTECT, null=True, blank=True)
    module = models.ForeignKey(Module, on_delete=models.PROTECT, null=True, blank=True)
    priority = models.CharField(max_length=10, choices=Priority.choices, blank=True)
    environment = models.TextField(blank=True)
    steps_to_reproduce = models.TextField(blank=True)
    expected_result = models.TextField(blank=True)
    actual_result = models.TextField(blank=True)
    related_request = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True)
    recurring_of = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True, related_name="recurring_requests"
    )
    status = models.CharField(max_length=24, choices=IssueStatus.choices, default=IssueStatus.DRAFT)
    stage = models.ForeignKey(
        WorkflowStage, on_delete=models.PROTECT, null=True, blank=True, related_name="issues"
    )
    version = models.PositiveIntegerField(default=1)
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="assigned_issues",
    )
    tentative_delivery_date = models.DateField(null=True, blank=True)
    tentative_delivery_later = models.BooleanField(default=False)
    actual_delivery_at = models.DateTimeField(null=True, blank=True)
    delivery_note = models.TextField(blank=True)
    deployment_details = models.TextField(blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    last_status_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_issues"
    )
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="submitted_issues",
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    embedding = VectorField(dimensions=384, null=True, blank=True)
    embedding_model_id = models.CharField(max_length=120, blank=True)
    embedding_preprocessing_version = models.CharField(max_length=40, blank=True)
    embedding_dimension = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]


class IssueEvent(models.Model):
    issue = models.ForeignKey(Issue, on_delete=models.PROTECT, related_name="events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    kind = models.CharField(max_length=40)
    from_status = models.CharField(max_length=24)
    to_status = models.CharField(max_length=24)
    reason = models.TextField(blank=True)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def save(self, *args: Any, **kwargs: Any) -> None:
        if self.pk is not None:
            raise ValueError("IssueEvent is append-only")
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> Any:
        raise ValueError("IssueEvent is append-only")


class WorkflowSettings(models.Model):
    """Singleton policy edited only by DataSoft administrators."""

    reopen_days = models.PositiveIntegerField(default=30)
    attachment_retention_days = models.PositiveIntegerField(default=90)


class MaskingPattern(models.Model):
    """An additive administrator managed rule; built-in OTP/card rules stay mandatory."""

    name = models.CharField(max_length=100, unique=True)
    pattern = models.CharField(max_length=200)
    replacement = models.CharField(max_length=80, default="[SENSITIVE]")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        permissions = [("view_unmasked_original", "Can view unmasked original issue text")]


class IssueOriginalText(models.Model):
    """Restricted text copy; OTPs and full card numbers are removed before storage."""

    issue = models.OneToOneField(Issue, on_delete=models.CASCADE, related_name="original_text")
    title = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)
