from django.core.management.base import BaseCommand

from domains.notifications.alerts import queue_sla_breach_alerts
from domains.notifications.worker import process_due_webhooks


class Command(BaseCommand):
    help = "Queue team chat alerts for SLA breaches, then deliver due alerts"

    def handle(self, *args, **options):
        queued = queue_sla_breach_alerts()
        sent = process_due_webhooks()
        self.stdout.write(f"Queued {queued} SLA alerts; delivered {sent} team chat alerts")
