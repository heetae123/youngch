from django.urls import URLPattern, URLResolver, path

from .views_public import PublicFileView

urlpatterns: list[URLPattern | URLResolver] = [
    path("files/<uuid:asset_id>", PublicFileView.as_view(), name="file-bare"),
    path("files/<uuid:asset_id>/", PublicFileView.as_view(), name="file"),
    path("files/<uuid:asset_id>/<path:filename>", PublicFileView.as_view(), name="file-named"),
]
