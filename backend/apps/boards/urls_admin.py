from django.urls import URLPattern, URLResolver, path

from . import views_admin as views

urlpatterns: list[URLPattern | URLResolver] = [
    path("boards", views.BoardListView.as_view(), name="boards"),
    path("boards/options", views.BoardOptionsView.as_view(), name="board-options"),
    path("boards/<int:pk>", views.BoardDetailView.as_view(), name="board"),
    path("posts", views.PostListView.as_view(), name="posts"),
    path("posts/<int:pk>", views.PostDetailView.as_view(), name="post"),
    path("posts/<int:pk>/draft", views.PostDraftView.as_view(), name="post-draft"),
    path("posts/<int:pk>/publish", views.PostPublishView.as_view(), name="post-publish"),
    path("posts/<int:pk>/unpublish", views.PostUnpublishView.as_view(), name="post-unpublish"),
    path("posts/<int:pk>/pin", views.PostPinView.as_view(), name="post-pin"),
    path("posts/<int:pk>/undelete", views.PostUndeleteView.as_view(), name="post-undelete"),
    path("posts/<int:pk>/revisions", views.PostRevisionListView.as_view(), name="post-revisions"),
    path("posts/<int:pk>/revisions/<int:rev_id>", views.PostRevisionDetailView.as_view(), name="post-revision"),
    path(
        "posts/<int:pk>/revisions/<int:rev_id>/restore",
        views.PostRestoreView.as_view(),
        name="post-restore",
    ),
    path("posts/<int:pk>/preview", views.PostPreviewView.as_view(), name="post-preview"),
]
