from django.urls import URLPattern, URLResolver, path

from . import views_admin as views

urlpatterns: list[URLPattern | URLResolver] = [
    path("seo/check", views.SeoCheckView.as_view(), name="seo-check"),
    path("seo/<str:kind>/<int:pk>", views.SeoMetadataView.as_view(), name="seo-metadata"),
    path("routes", views.RouteListView.as_view(), name="route-list"),
    path("routes/target/<str:kind>/<int:pk>", views.RouteTargetView.as_view(), name="route-target"),
    path("routes/<int:pk>", views.RouteDetailView.as_view(), name="route-detail"),
    path("redirects", views.RedirectListView.as_view(), name="redirect-list"),
    path("redirects/<int:pk>", views.RedirectDetailView.as_view(), name="redirect-detail"),
    path("legacy-map", views.LegacyMapListView.as_view(), name="legacy-map"),
    path("migration-runs", views.MigrationRunListView.as_view(), name="migration-runs"),
]
