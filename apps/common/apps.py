from django.apps import AppConfig


class CommonConfig(AppConfig):
    name = "apps.common"
    label = "common"

    def ready(self) -> None:
        from . import checks  # noqa: F401  (enregistre les system checks de sécurité)
