from django.conf import settings
from django.db import models

from domains.products.models import Product
from domains.tenants.models import Organization


class Announcement(models.Model):
    class Severity(models.TextChoices):
        INFO = "INFO", "Info"
        MAINTENANCE = "MAINTENANCE", "Maintenance"
        KNOWN_ISSUE = "KNOWN_ISSUE", "Known issue"
        OUTAGE = "OUTAGE", "Outage"
        RESOLVED = "RESOLVED", "Resolved"

    title = models.CharField(max_length=200)
    body = models.CharField(max_length=4000)
    severity = models.CharField(max_length=20, choices=Severity.choices)
    product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.PROTECT)
    organizations = models.ManyToManyField(Organization, blank=True, related_name="announcements")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-starts_at", "-id"]
