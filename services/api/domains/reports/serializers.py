from rest_framework import serializers


class DetailedReportRowSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    reference_id = serializers.CharField()
    bank = serializers.CharField()
    issue_officer = serializers.CharField()
    title = serializers.CharField()
    issue_detail = serializers.CharField()
    status = serializers.CharField()
    creation_date = serializers.CharField()
    submission_date = serializers.CharField(allow_null=True)
    tentative_delivery_date = serializers.CharField(allow_null=True)
    actual_delivery_date = serializers.CharField(allow_null=True)
    last_status_update_date = serializers.CharField(allow_null=True)
    closure_date = serializers.CharField(allow_null=True)
    is_overdue = serializers.BooleanField()
    response_due_date = serializers.CharField()


class SummaryReportSerializer(serializers.Serializer):
    total = serializers.IntegerField()
    by_status = serializers.DictField(child=serializers.IntegerField())
    by_month = serializers.DictField(child=serializers.IntegerField())
    by_bank = serializers.DictField(child=serializers.IntegerField(), required=False)
    reopened_count = serializers.IntegerField()
    recurring_count = serializers.IntegerField()


class DashboardCountsSerializer(serializers.Serializer):
    total = serializers.IntegerField()
    by_status = serializers.DictField(child=serializers.IntegerField())
    pending_intake = serializers.IntegerField(required=False)
    recent_deliveries = serializers.IntegerField(required=False)
    overdue = serializers.IntegerField(required=False)
    by_bank = serializers.DictField(child=serializers.IntegerField(), required=False)


class ReportBankSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()


class AnalyticsSerializer(serializers.Serializer):
    """Structured analytics payload; component sections are intentionally extensible."""

    kpis = serializers.DictField(child=serializers.JSONField())
    created_vs_closed = serializers.ListField(
        child=serializers.DictField(child=serializers.JSONField())
    )
    response_time = serializers.DictField(child=serializers.JSONField())
    resolution_time = serializers.DictField(child=serializers.JSONField())
    sla = serializers.DictField(child=serializers.JSONField())
    reopen_rate = serializers.DictField(child=serializers.JSONField())
    verification_failed_rate = serializers.DictField(child=serializers.JSONField())
    cumulative_flow = serializers.ListField(
        child=serializers.DictField(child=serializers.JSONField())
    )
    cycle_time = serializers.ListField(child=serializers.DictField(child=serializers.JSONField()))
    throughput = serializers.ListField(child=serializers.DictField(child=serializers.JSONField()))
    aging_wip = serializers.ListField(child=serializers.DictField(child=serializers.JSONField()))
    distributions = serializers.DictField(child=serializers.JSONField())
    workload = serializers.DictField(child=serializers.IntegerField(), required=False)
    suggestion_acceptance = serializers.DictField(
        child=serializers.DictField(child=serializers.JSONField()), required=False
    )
