from django.core.management.base import BaseCommand

from domains.notifications.worker import process_due, process_due_webhooks


class Command(BaseCommand):
    help = "Process due email and team chat (Discord/Slack) outbox rows"

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=100)

    def handle(self, *args, **options):
        limit = max(0, options["limit"])
        count = process_due(limit=limit)
        webhooks = process_due_webhooks(limit=limit)
        self.stdout.write(f"Processed {count} outbox rows")
        self.stdout.write(f"Processed {webhooks} team chat alerts")
