import django.db.models.deletion
from django.db import migrations, models


def seed_default_policies(apps, schema_editor):
    Policy = apps.get_model("sla", "SlaPolicy")
    defaults = (("LOW", 24, 120), ("MEDIUM", 8, 72), ("HIGH", 4, 24), ("CRITICAL", 1, 8))
    for priority, response, resolution in defaults:
        Policy.objects.get_or_create(
            organization=None,
            priority=priority,
            defaults={
                "first_response_hours": response,
                "resolution_hours": resolution,
                "at_risk_percent": 75,
                "is_active": True,
            },
        )


class Migration(migrations.Migration):
    initial = True
    dependencies = [
        ("tenants", "0002_organization_contact_email"),
        ("issues", "0009_issue_stage"),
    ]
    operations = [
        migrations.CreateModel(
            name="SlaPolicy",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                (
                    "priority",
                    models.CharField(
                        choices=[
                            ("LOW", "Low"),
                            ("MEDIUM", "Medium"),
                            ("HIGH", "High"),
                            ("CRITICAL", "Critical"),
                        ],
                        max_length=10,
                    ),
                ),
                ("first_response_hours", models.PositiveIntegerField()),
                ("resolution_hours", models.PositiveIntegerField()),
                ("at_risk_percent", models.PositiveSmallIntegerField(default=75)),
                ("is_active", models.BooleanField(default=True)),
                (
                    "organization",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="sla_policies",
                        to="tenants.organization",
                    ),
                ),
            ],
            options={"ordering": ["priority", "organization_id"]},
        ),
        migrations.AddConstraint(
            model_name="slapolicy",
            constraint=models.UniqueConstraint(
                condition=models.Q(("organization__isnull", False)),
                fields=("organization", "priority"),
                name="unique_sla_org_priority",
            ),
        ),
        migrations.AddConstraint(
            model_name="slapolicy",
            constraint=models.UniqueConstraint(
                condition=models.Q(("organization__isnull", True)),
                fields=("priority",),
                name="unique_sla_default_priority",
            ),
        ),
        migrations.AddConstraint(
            model_name="slapolicy",
            constraint=models.CheckConstraint(
                condition=models.Q(("at_risk_percent__gte", 1), ("at_risk_percent__lte", 99)),
                name="sla_at_risk_percent_range",
            ),
        ),
        migrations.RunPython(seed_default_policies, migrations.RunPython.noop),
    ]
