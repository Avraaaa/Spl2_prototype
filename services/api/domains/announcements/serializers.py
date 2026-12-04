from rest_framework import serializers

from domains.tenants.models import Organization

from .models import Announcement


class AnnouncementSerializer(serializers.ModelSerializer):
    organization_ids = serializers.PrimaryKeyRelatedField(
        source="organizations",
        queryset=Organization.objects.filter(kind="BANK"),
        many=True,
        required=False,
    )

    class Meta:
        model = Announcement
        fields = [
            "id",
            "title",
            "body",
            "severity",
            "product",
            "organization_ids",
            "starts_at",
            "ends_at",
            "created_by",
            "created_at",
            "updated_at",
            "is_active",
        ]
        read_only_fields = ["id", "created_by", "created_at", "updated_at"]

    def validate(self, attrs):
        starts_at = attrs.get("starts_at", getattr(self.instance, "starts_at", None))
        ends_at = attrs.get("ends_at", getattr(self.instance, "ends_at", None))
        if ends_at is not None and starts_at is not None and ends_at <= starts_at:
            raise serializers.ValidationError({"ends_at": "Must be later than start time."})
        return attrs


class ActiveAnnouncementSerializer(serializers.ModelSerializer):
    class Meta:
        model = Announcement
        fields = ["id", "title", "body", "severity", "product", "starts_at", "ends_at"]


class AnnouncementOrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = ["id", "name", "code"]
