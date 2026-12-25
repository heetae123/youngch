from django.urls import URLPattern, URLResolver, path

from . import views_admin as views

urlpatterns: list[URLPattern | URLResolver] = [
    path("config", views.ConfigView.as_view(), name="config"),
    path("site", views.SiteView.as_view(), name="site"),
    path("site/<str:key>", views.SiteSettingView.as_view(), name="site-setting"),
    path("theme", views.ThemeView.as_view(), name="theme"),
    path("menus", views.MenuListView.as_view(), name="menu-list"),
    path("menus/reorder", views.MenuReorderView.as_view(), name="menu-reorder"),
    path("menus/<int:menu_id>", views.MenuDetailView.as_view(), name="menu-detail"),
    path("block-types", views.BlockTypesView.as_view(), name="block-types"),
    path("pages", views.PageListView.as_view(), name="page-list"),
    path("pages/options", views.PageOptionsView.as_view(), name="page-options"),
    path("pages/home", views.PageHomeView.as_view(), name="page-home"),
    path("pages/<int:page_id>", views.PageDetailView.as_view(), name="page-detail"),
    path("pages/<int:page_id>/draft", views.PageDraftView.as_view(), name="page-draft"),
    path("pages/<int:page_id>/publish", views.PagePublishView.as_view(), name="page-publish"),
    path("pages/<int:page_id>/unpublish", views.PageUnpublishView.as_view(), name="page-unpublish"),
    path("pages/<int:page_id>/preview", views.PagePreviewView.as_view(), name="page-preview"),
    path("pages/<int:page_id>/revisions", views.PageRevisionListView.as_view(), name="page-revisions"),
    path(
        "pages/<int:page_id>/revisions/<int:revision_id>",
        views.PageRevisionDetailView.as_view(),
        name="page-revision",
    ),
    path(
        "pages/<int:page_id>/revisions/<int:revision_id>/restore",
        views.PageRestoreView.as_view(),
        name="page-restore",
    ),
]
