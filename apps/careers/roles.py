"""The role question of the application form follows the Careers page (T59, D103).

The application's request questions (RequestSchema "application", D53) have a ``role``
question: one option for each open role of the Careers page (key ``role_key``, label
"title, office or location") and "General application" last. ``sync_role_question``
writes those options when they differ: when the Careers page is published, when
``seed_site`` runs, and when the form is opened from the Careers page (so a role whose
closing date passed leaves the list without a publish). A ``role`` question of another
type (the short text of T23) becomes the list.
"""

from __future__ import annotations

from django.utils import translation
from django.utils.translation import gettext as _
from wagtail.models import Locale
from zeneon_cms.requests.models import RequestSchema

GENERAL = "general"
NO_REVEAL = {"key": "", "label": ""}


def role_options(page, today=None) -> list[dict]:
    with translation.override(page.locale.language_code):
        general = _("General application")
    options = [
        {"key": role["key"], "label": role["answer"], "reveals": dict(NO_REVEAL)}
        for role in page.open_roles(today)
    ]
    options.append({"key": GENERAL, "label": general, "reveals": dict(NO_REVEAL)})
    return options


def _schema(page):
    default = page.get_translation_or_none(Locale.get_default()) or page
    return RequestSchema.objects.filter(topic_id=default.pk, locale_id=page.locale_id).first()


def sync_role_question(page, today=None) -> bool:
    """Write the open roles into the ``role`` question of this page's schema in its
    language. True when the schema changed."""
    schema = _schema(page)
    if schema is None:
        return False
    rows = list(schema.questions.raw_data)
    options = role_options(page, today)
    changed = False
    for index, row in enumerate(rows):
        value = dict(row.get("value") or {})
        if value.get("key") != "role":
            continue
        if row.get("type") != "single" or value.get("options") != options:
            value["options"] = options
            rows[index] = {**row, "type": "single", "value": value}
            changed = True
    if changed:
        schema.questions = rows
        schema.save()
    return changed


def on_publish(sender, instance, **kwargs) -> None:
    from apps.careers.models import CareersPage

    page = instance.specific if hasattr(instance, "specific") else instance
    if isinstance(page, CareersPage):
        sync_role_question(page)
