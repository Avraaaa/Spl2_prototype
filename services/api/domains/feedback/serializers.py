from rest_framework import serializers

from .models import SatisfactionRating


class RatingCreateSerializer(serializers.Serializer):
    issue = serializers.IntegerField(min_value=1)
    score = serializers.IntegerField(min_value=1, max_value=5)
    comment = serializers.CharField(required=False, allow_blank=True, max_length=1000)


class RatingSerializer(serializers.ModelSerializer):
    issue_reference = serializers.CharField(
        source="issue.reference", read_only=True, allow_null=True
    )

    class Meta:
        model = SatisfactionRating
        fields = ["id", "issue", "issue_reference", "score", "comment", "rated_by", "created_at"]


class RatingSummarySerializer(serializers.Serializer):
    average = serializers.FloatField(allow_null=True)
    count = serializers.IntegerField()
    distribution = serializers.DictField(child=serializers.IntegerField())
    recent_comments = RatingSerializer(many=True)
