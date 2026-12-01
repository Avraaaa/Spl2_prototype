from rest_framework import serializers

from .models import ReplyTemplate


class ReplyTemplateSerializer(serializers.ModelSerializer):
    owner_name = serializers.CharField(
        source="owner.account.full_name", read_only=True, allow_null=True
    )

    class Meta:
        model = ReplyTemplate
        fields = (
            "id",
            "name",
            "body",
            "category",
            "is_shared",
            "owner",
            "owner_name",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "owner", "owner_name", "created_at", "updated_at")


class ReplyTemplateWriteSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120, trim_whitespace=True)
    body = serializers.CharField(max_length=4000, trim_whitespace=False)
    category = serializers.CharField(
        max_length=100, required=False, allow_blank=True, trim_whitespace=True
    )
    is_shared = serializers.BooleanField(required=False)

    def validate_name(self, value):
        if not value:
            raise serializers.ValidationError("Name is required.")
        return value

    def validate_body(self, value):
        if not value.strip():
            raise serializers.ValidationError("Body is required.")
        return value


class ReplyTemplateEditSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120, required=False, trim_whitespace=True)
    body = serializers.CharField(max_length=4000, required=False, trim_whitespace=False)
    category = serializers.CharField(
        max_length=100, required=False, allow_blank=True, trim_whitespace=True
    )
    is_shared = serializers.BooleanField(required=False)

    def validate_name(self, value):
        if not value:
            raise serializers.ValidationError("Name is required.")
        return value

    def validate_body(self, value):
        if not value.strip():
            raise serializers.ValidationError("Body is required.")
        return value


class RenderRequestSerializer(serializers.Serializer):
    issue = serializers.IntegerField(min_value=1)


class RenderResponseSerializer(serializers.Serializer):
    body = serializers.CharField()
