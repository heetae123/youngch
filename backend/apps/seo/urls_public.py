from django.urls import URLPattern, URLResolver, path

from .views_public import ResolveView, SearchView, SitemapView

urlpatterns: list[URLPattern | URLResolver] = [
    path("resolve", ResolveView.as_view(), name="resolve"),
    path("sitemap", SitemapView.as_view(), name="sitemap"),
    path("search", SearchView.as_view(), name="search"),
]
