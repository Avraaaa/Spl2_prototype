from django.urls import path

from .api import (
    ActiveAnnouncementListView,
    AnnouncementDetailView,
    AnnouncementListCreateView,
    AnnouncementOrganizationListView,
)

urlpatterns = [
    path("announcements/", AnnouncementListCreateView.as_view(), name="announcement-list-create"),
    path(
        "announcements/organizations/",
        AnnouncementOrganizationListView.as_view(),
        name="announcement-organizations",
    ),
    path("announcements/active/", ActiveAnnouncementListView.as_view(), name="announcement-active"),
    path(
        "announcements/<int:announcement_id>/",
        AnnouncementDetailView.as_view(),
        name="announcement-detail",
    ),
]
