from django.urls import path

from .api import SlaIssuesView, SlaPoliciesView, SlaPolicyDetailView, SlaSummaryView

urlpatterns = [
    path("sla/policies/", SlaPoliciesView.as_view(), name="sla-policies"),
    path("sla/policies/<int:policy_id>/", SlaPolicyDetailView.as_view(), name="sla-policy-detail"),
    path("sla/issues/", SlaIssuesView.as_view(), name="sla-issues"),
    path("sla/summary/", SlaSummaryView.as_view(), name="sla-summary"),
]
