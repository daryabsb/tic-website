from django.apps import AppConfig


class CareersConfig(AppConfig):
    name = "apps.careers"
    label = "careers"
    verbose_name = "TIC careers"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from wagtail.signals import page_published

        from apps.careers.roles import on_publish

        # T59 (D103): the form's role list follows the open roles.
        page_published.connect(on_publish, dispatch_uid="tic-careers-roles")
