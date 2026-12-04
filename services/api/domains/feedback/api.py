from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from domains.accounts.permissions import HasPortalAccount, PasswordChangeCompleted

from .serializers import RatingCreateSerializer, RatingSerializer, RatingSummarySerializer
from .services import create_rating, rating_for_user, rating_summary

PERMISSIONS = [IsAuthenticated, HasPortalAccount, PasswordChangeCompleted]


class RatingListView(APIView):
    permission_classes = PERMISSIONS

    @extend_schema(
        request=RatingCreateSerializer,
        responses={201: RatingSerializer},
        tags=["feedback"],
    )
    def post(self, request):
        serializer = RatingCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        rating = create_rating(
            user=request.user,
            issue_id=values["issue"],
            score=values["score"],
            comment=values.get("comment", ""),
        )
        return Response(RatingSerializer(rating).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        parameters=[OpenApiParameter("issue", int, required=True)],
        responses={200: RatingSerializer},
        tags=["feedback"],
    )
    def get(self, request):
        issue = request.query_params.get("issue")
        try:
            issue_id = int(issue or "")
        except ValueError as exc:
            raise ValidationError({"issue": "Provide a valid issue ID."}) from exc
        rating = rating_for_user(user=request.user, issue_id=issue_id)
        return Response(RatingSerializer(rating).data)


class RatingSummaryView(APIView):
    permission_classes = PERMISSIONS

    @extend_schema(
        parameters=[OpenApiParameter("organization", int, required=False)],
        responses={200: RatingSummarySerializer},
        tags=["feedback"],
    )
    def get(self, request):
        organization = request.query_params.get("organization")
        try:
            organization_id = int(organization) if organization else None
        except ValueError as exc:
            raise ValidationError({"organization": "Provide a valid organization ID."}) from exc
        summary = rating_summary(user=request.user, organization_id=organization_id)
        return Response(RatingSummarySerializer(summary).data)
