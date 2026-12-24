from django.urls import URLPattern, URLResolver, path

from . import views

urlpatterns: list[URLPattern | URLResolver] = [
    path("dashboard", views.DashboardView.as_view(), name="dashboard"),
    path("ops/status", views.OpsStatusView.as_view(), name="ops-status"),
    path("ops/backups", views.BackupListView.as_view(), name="ops-backups"),
]
