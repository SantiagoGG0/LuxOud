from django.apps import AppConfig


class ReceivablesConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'receivables'
    verbose_name = 'Cuentas de cobro'

    def ready(self):
        from . import signals  # noqa: F401
