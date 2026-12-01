from django.urls import path

from .api import ReplyTemplateDetailView, ReplyTemplateListView, ReplyTemplateRenderView

urlpatterns = [
    path("macros/templates/", ReplyTemplateListView.as_view(), name="macro-template-list"),
    path(
        "macros/templates/<int:id>/",
        ReplyTemplateDetailView.as_view(),
        name="macro-template-detail",
    ),
    path(
        "macros/templates/<int:id>/render/",
        ReplyTemplateRenderView.as_view(),
        name="macro-template-render",
    ),
]
