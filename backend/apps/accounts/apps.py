from typing import Any

from django.apps import AppConfig
from django.apps import apps as global_apps
from django.db.models.signals import post_migrate


def _create_default_roles(apps: Any = global_apps, **kwargs: Any) -> None:
    try:
        apps.get_model("accounts", "Role")
    except LookupError:  # accounts 의 migration 을 모두 되돌린 경우
        return
    from .defaults import ensure_default_roles

    ensure_default_roles()


class AccountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.accounts"

    def ready(self) -> None:
        post_migrate.connect(_create_default_roles, sender=self, dispatch_uid="accounts.default_roles")
