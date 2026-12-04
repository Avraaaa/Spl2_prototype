from django.urls import path

from .api import RatingListView, RatingSummaryView

urlpatterns = [
    path("feedback/ratings/", RatingListView.as_view(), name="feedback-ratings"),
    path("feedback/summary/", RatingSummaryView.as_view(), name="feedback-summary"),
]
