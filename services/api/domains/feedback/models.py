from django.conf import settings
from django.db import models

from domains.issues.models import Issue
from domains.tenants.models import Organization


class SatisfactionRating(models.Model):
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="satisfaction_ratings"
    )
    issue = models.OneToOneField(
        Issue, on_delete=models.PROTECT, related_name="satisfaction_rating"
    )
    rated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="satisfaction_ratings"
    )
    score = models.PositiveSmallIntegerField()
    comment = models.TextField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(score__gte=1, score__lte=5), name="feedback_score_1_to_5"
            ),
        ]
