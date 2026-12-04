from typing import Any

from django.core.management.base import BaseCommand

from domains.attachments.retention import purge_expired_attachments


class Command(BaseCommand):
    help = "Delete stored files of attachments whose request closed longer ago than the retention period."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--dry-run", action="store_true", help="List counts only; change nothing."
        )

    def handle(self, *args: Any, **options: Any) -> None:
        dry_run = bool(options["dry_run"])
        results = purge_expired_attachments(dry_run=dry_run)
        verb = "would purge" if dry_run else "purged"
        self.stdout.write(f"Attachments {verb}: {len(results)}")
