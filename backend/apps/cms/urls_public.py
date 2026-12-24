from django.urls import URLPattern, URLResolver, path

from . import views_public as views

urlpatterns: list[URLPattern | URLResolver] = [
    path("site", views.SiteView.as_view(), name="site"),
    path("menus", views.MenusView.as_view(), name="menus"),
    path("home", views.HomeView.as_view(), name="home"),
    path("pages/<slug:slug>", views.PageView.as_view(), name="page"),
]
