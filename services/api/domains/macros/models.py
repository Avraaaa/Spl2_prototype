from django.conf import settings
from django.db import models


class ReplyTemplate(models.Model):
    name = models.CharField(max_length=120)
    body = models.CharField(max_length=4000)
    category = models.CharField(max_length=100, blank=True)
    is_shared = models.BooleanField(default=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="reply_templates",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["category", "name", "id"]
