from django.urls import URLPattern, URLResolver, path

from . import views_public

urlpatterns: list[URLPattern | URLResolver] = [
    path("boards/<slug:slug>", views_public.PublicBoardView.as_view(), name="board-detail"),
    path("boards/<slug:slug>/posts", views_public.PublicPostListView.as_view(), name="board-posts"),
    path("boards/<slug:slug>/posts/<int:post_id>", views_public.PublicPostDetailView.as_view(), name="board-post"),
]
