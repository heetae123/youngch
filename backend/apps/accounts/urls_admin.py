from django.urls import URLPattern, URLResolver, path

from . import views

urlpatterns: list[URLPattern | URLResolver] = [
    path("auth/csrf", views.CsrfView.as_view(), name="auth-csrf"),
    path("auth/login", views.LoginView.as_view(), name="auth-login"),
    path("auth/logout", views.LogoutView.as_view(), name="auth-logout"),
    path("auth/me", views.MeView.as_view(), name="auth-me"),
    path("auth/password", views.PasswordView.as_view(), name="auth-password"),
    path("users", views.UserListView.as_view(), name="user-list"),
    path("users/<int:pk>", views.UserDetailView.as_view(), name="user-detail"),
    path("users/<int:pk>/set-password", views.UserSetPasswordView.as_view(), name="user-set-password"),
    path("roles", views.RoleListView.as_view(), name="role-list"),
    path("roles/<int:pk>", views.RoleDetailView.as_view(), name="role-detail"),
    path("capabilities", views.CapabilitiesView.as_view(), name="capabilities"),
]
