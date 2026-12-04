from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def seed_templates(apps, schema_editor):
    ReplyTemplate = apps.get_model("macros", "ReplyTemplate")
    templates = [
        (
            "Need more information",
            "Could you share {{reference}} and any additional details that may help us investigate?",
            "Clarification",
        ),
        (
            "Steps to reproduce",
            "Please provide the steps to reproduce this issue, including the expected and actual result.",
            "Clarification",
        ),
        (
            "Ready for verification",
            "The fix for {{reference}} is ready for verification. Please review it and share your result.",
            "Verification",
        ),
        (
            "Fix delivered",
            "The fix for {{reference}} ({{title}}) has been delivered. Please verify it at your convenience.",
            "Delivery",
        ),
    ]
    for name, body, category in templates:
        ReplyTemplate.objects.get_or_create(
            name=name,
            defaults={"body": body, "category": category, "is_shared": True, "owner": None},
        )


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="ReplyTemplate",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120)),
                ("body", models.CharField(max_length=4000)),
                ("category", models.CharField(blank=True, max_length=100)),
                ("is_shared", models.BooleanField(default=False)),
                (
                    "owner",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="reply_templates",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["category", "name", "id"]},
        ),
        migrations.RunPython(seed_templates, migrations.RunPython.noop),
    ]
