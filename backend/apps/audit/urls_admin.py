from django.urls import URLPattern, URLResolver, path

from . import views

urlpatterns: list[URLPattern | URLResolver] = [
    path("audit", views.AuditListView.as_view(), name="audit-list"),
    path("audit/actors", views.AuditActorListView.as_view(), name="audit-actors"),
]
