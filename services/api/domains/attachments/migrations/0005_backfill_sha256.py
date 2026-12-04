import hashlib

from django.db import migrations


def backfill(apps, schema_editor):
    Attachment = apps.get_model("attachments", "Attachment")
    for row in Attachment.objects.filter(sha256="", purged_at__isnull=True).exclude(file=""):
        try:
            digest = hashlib.sha256()
            with row.file.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(chunk)
        except (OSError, ValueError):
            continue
        row.sha256 = digest.hexdigest()
        row.save(update_fields=["sha256"])


class Migration(migrations.Migration):
    dependencies = [("attachments", "0004_attachment_purged_at_attachment_sha256")]
    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
