"""``{% load tic %}``: the TIC site's own template tags.

- `{% site_nav as items %}`: the live, in-menu pages under the active language's home.
- `{% home_page as home %}`: the live home page of the active language.
- `{% whatsapp_url "text" as url %}`: wa.me link to SiteSettings.whatsapp_number ("" when
  blank). Per-office numbers come with the offices work (#20).
- `{% request_url as url %}`: the quote form of the active language;
  `{% request_url page as url %}` opens it on that page as the topic (step 1 skipped).
- `{% request_head flow as head %}`: the request page's heading and lead for the
  form's topic: a quote, or a complaint, an application, a course registration (T23).
- `{% absolute_static 'img/x.png' %}`: a static file's full URL (emails).
- `{% request_office submission as office %}`: the office that received a request (T17).
- `{% latest_articles 3 as articles %}`: newest live articles of the active language.
- `{% public_marks as marks %}`: the accreditation marks we may show (T22; footer).
- `{% accreditation_href "ANAB" as href %}`: the link to that body's block on the
  Accreditations page of the active language ("" when there is no such public row or
  page). The footer marks and the home proof strip link there (T44, D87).
- `{{ number|isolate }}`: the number in a left-to-right isolate, for a sentence in Arabic.
- `{{ page|is_within:item }}`: True when ``page`` is ``item`` or one of its descendants.
- `{{ cards|all_photos:"image" }}`: True when every card has that photo (R3 rule 4.1:
  a card grid is all photo cards or all text cards, never a grey plate; T40, D79).
- `{{ pages|live_pages }}`: the live pages of a list, as their specific type.
- `{{ title|after_country:country }}`: the title without a leading country name.
"""

from django import template
from django.conf import settings
from django.templatetags.static import static
from django.urls import reverse
from django.utils.safestring import SafeString, mark_safe
from django.utils.translation import get_language, gettext
from zeneon_cms.core.models import SiteSettings
from zeneon_cms.requests.links import whatsapp_url as build_whatsapp_url

register = template.Library()


def _home():
    from apps.pages.models import HomePage

    homes = HomePage.objects.live()
    return (
        homes.filter(locale__language_code=get_language()).first()
        or homes.filter(locale__language_code=settings.LANGUAGE_CODE).first()
    )


@register.simple_tag
def home_page():
    return _home()


@register.simple_tag
def site_nav():
    """Live, in-menu pages directly under the active language's home page."""
    home = _home()
    if home is None:
        return []
    return list(home.get_children().live().public().in_menu().specific())


@register.simple_tag
def whatsapp_url(text=""):
    return build_whatsapp_url(SiteSettings.load().whatsapp_number, text)


@register.simple_tag
def request_url(page=None):
    url = reverse("zeneon_requests_form:request")
    return f"{url}?topic={page.pk}" if page is not None and page.pk else url


@register.simple_tag
def request_head(flow):
    from apps.services.intake import form_kind

    page = flow.topic_page if flow is not None else None
    kind = form_kind(page)
    if kind == "complaint":
        return {
            "title": gettext("Complaints and appeals"),
            "lead": gettext(
                "Tell us what happened. A person who was not involved in the work reads it "
                "and answers you in writing."
            ),
        }
    if kind == "application":
        return {
            "title": gettext("Apply"),
            "lead": gettext(
                "Tell us about you and add your CV (PDF or Word). HR and the hiring office read it."
            ),
        }
    if kind == "course":
        return {"title": gettext("Register for a course"), "lead": page.title}
    if kind == "callback":
        return {
            "title": gettext("Ask us to contact you"),
            "lead": gettext(
                "Leave your details. The office for your country calls or emails you back."
            ),
        }
    return {
        "title": gettext("Request a quote"),
        "lead": gettext(
            "One form for quotes and questions. We send it to the office that handles your "
            "country and service."
        ),
    }


@register.simple_tag
def absolute_static(path):
    """A static file's full URL, for emails (the public base URL + the static URL)."""
    base = getattr(settings, "WAGTAILADMIN_BASE_URL", "").rstrip("/")
    return base + static(path)


@register.simple_tag
def request_office(submission):
    from apps.services.intake import office_for

    return office_for(submission)


@register.simple_tag
def latest_articles(count=3):
    """The newest articles of the active language. Empty until the TIC news app (#23)."""
    return []


@register.filter
def isolate(value):
    """A left-to-right isolate (U+2066 … U+2069) around a phone number in a sentence:
    in Arabic the number keeps its order. For a whole element, use <bdi>."""
    return f"⁦{value}⁩" if value else value


@register.filter
def all_photos(items, attr="header_image"):
    items = list(items or ())
    if not items:
        return False
    for item in items:
        value = item.get(attr) if hasattr(item, "get") and not hasattr(item, "pk") else None
        if value is None:
            value = getattr(item, attr, None)
        if not value:
            return False
    return True


@register.filter
def live_pages(pages):
    """The live pages of a list, as their specific type."""
    return [page.specific for page in (pages or ()) if page and page.live]


@register.filter
def after_country(title, country):
    """The title without a leading country name: "Iraq Certificate of Conformity" with
    "Iraq" is "Certificate of Conformity" (the country tile shows the country itself)."""
    title, country = str(title or ""), str(country or "")
    if country and title.startswith(country):
        rest = title[len(country) :].lstrip(" ·-–—:")
        return rest or title
    return title


@register.filter
def is_within(page, item):
    if page is None or item is None or not hasattr(page, "path"):
        return False
    return page.pk == item.pk or page.path.startswith(item.path)


@register.simple_tag
def office_list():
    """Live office pages of the active language, head office first (T20)."""
    from apps.offices.models import OfficePage

    home = _home()
    if home is None:
        return []
    return list(
        OfficePage.objects.descendant_of(home).live().public().order_by("-is_head_office", "title")
    )


@register.simple_tag
def office_index_url():
    """The active language's office index URL, or "" (T20)."""
    from apps.offices.models import OfficeIndexPage

    home = _home()
    index = OfficeIndexPage.objects.child_of(home).live().first() if home else None
    return index.url if index else ""


@register.simple_tag
def cta_channels(page=None):
    """The numbers of the CTA band: the page's office, else the head office (T20)."""
    from apps.offices.channels import channels_for

    return channels_for(page)


@register.simple_tag
def public_marks():
    """The marks we may show (T22): public Accreditation rows with ``show_mark``."""
    from apps.trust.models import Accreditation

    return list(Accreditation.objects.marks())


def _accreditations_url():
    from apps.trust.models import AccreditationsPage

    pages = AccreditationsPage.objects.live().public()
    page = (
        pages.filter(locale__language_code=get_language()).first()
        or pages.filter(locale__language_code=settings.LANGUAGE_CODE).first()
    )
    return page.url if page else ""


@register.simple_tag
def accreditation_href(body):
    """The Accreditations page link with the anchor of the public row named ``body``."""
    from apps.trust.models import Accreditation

    row = Accreditation.objects.public().filter(body=body).first()
    url = _accreditations_url() if row else ""
    return f"{url}#{row.anchor}" if url else ""


@register.simple_tag
def resources_tabs(page):
    """The resource pages of the page's language for the tab strip (T25, D56)."""
    from apps.resources.tabs import resource_pages

    return [(item, item.pk == page.pk) for item in resource_pages(page.locale)]


EVENT_NAMES = {
    "": "quote-sent",
    "complaint": "complaint-sent",
    "application": "application-sent",
    "course": "course-registration-sent",
}


@register.simple_tag
def request_event(submission):
    """The Umami event of the sent page (master plan 11; T26, D57): its name by form and
    the office and service group it went to. consent.js sends it after consent."""
    from apps.services.intake import form_kind, routing_facts

    facts = routing_facts(submission)
    data = {"office": submission.routed_to or ""}
    for key in ("service_group", "program"):
        if facts.get(key):
            data[key.replace("_", "-")] = facts[key]
    return {"name": EVENT_NAMES[form_kind(submission.topic)], "data": data}


@register.simple_tag
def privacy_url():
    """The live privacy policy page of the active language, for the consent banner."""
    from apps.trust.models import ContentPage

    home = _home()
    if home is None:
        return ""
    page = ContentPage.objects.live().filter(locale=home.locale, slug="privacy").first()
    return page.url if page else ""


@register.simple_tag
def qr_svg(url: str) -> SafeString:
    """The QR code of ``url`` as inline SVG, made here (T53, D97): no outside service, so
    it works in mainland China. Black on white, error level M, a 4-module quiet zone."""
    import segno

    code = segno.make(url, error="m")
    svg = code.svg_inline(svgclass="share__qr", dark="#000", light="#fff", title=url, omitsize=True)
    return mark_safe(svg)  # noqa: S308 (segno's own SVG; the URL is escaped in <title>)
