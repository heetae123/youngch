from django.urls import URLPattern, URLResolver, path

from .views_admin import MediaDetailView, MediaDownloadView, MediaListView

urlpatterns: list[URLPattern | URLResolver] = [
    path("media", MediaListView.as_view(), name="media-list"),
    path("media/<uuid:asset_id>", MediaDetailView.as_view(), name="media-detail"),
    path("media/<uuid:asset_id>/download", MediaDownloadView.as_view(), name="media-download"),
]
