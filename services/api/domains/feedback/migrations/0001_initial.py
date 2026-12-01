import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [
        ("issues", "0009_issue_stage"),
        ("tenants", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(
            name="SatisfactionRating",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("score", models.PositiveSmallIntegerField()),
                ("comment", models.TextField(blank=True, max_length=1000)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("issue", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="satisfaction_rating", to="issues.issue")),
                ("organization", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="satisfaction_ratings", to="tenants.organization")),
                ("rated_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="satisfaction_ratings", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created_at", "-pk"]},
        ),
        migrations.AddConstraint(
            model_name="satisfactionrating",
            constraint=models.CheckConstraint(condition=models.Q(score__gte=1, score__lte=5), name="feedback_score_1_to_5"),
        ),
    ]
