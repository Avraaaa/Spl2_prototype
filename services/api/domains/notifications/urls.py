from django.urls import path

from .alert_api import AlertChannelDetailView, AlertChannelListView, AlertChannelTestView
from .api import (
    NotificationListView,
    NotificationReadAllView,
    NotificationReadView,
    UnreadCountView,
)

urlpatterns = [
    path("notifications/", NotificationListView.as_view(), name="notification-list"),
    path(
        "notifications/unread-count/", UnreadCountView.as_view(), name="notification-unread-count"
    ),
    path(
        "notifications/read-all/", NotificationReadAllView.as_view(), name="notification-read-all"
    ),
    path("notifications/<int:id>/read/", NotificationReadView.as_view(), name="notification-read"),
    path("alert-channels/", AlertChannelListView.as_view(), name="alert-channel-list"),
    path("alert-channels/<int:id>/", AlertChannelDetailView.as_view(), name="alert-channel-detail"),
    path(
        "alert-channels/<int:id>/test/", AlertChannelTestView.as_view(), name="alert-channel-test"
    ),
]
