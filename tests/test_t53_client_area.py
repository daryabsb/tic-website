"""T53 (D97): the Client area page (Darya, Dec 8, 2026). A hub: share the page by QR code
and link (first on phones), the site's sections, how every service works, the offices by
country, and "Ask us to contact you" (a request routed by country)."""

import re
from urllib.parse import quote

import pytest
import segno
from zeneon_cms.contact import spam
from zeneon_cms.requests.models import Submission

from apps.offices.models import OfficePage
from apps.pages.models import ClientAreaPage
from apps.pages.templatetags.tic import qr_svg
from apps.services.intake import form_kind

URL = "/en/client-area/"


@pytest.fixture
def seeded(seeded_home):
    return seeded_home


def test_the_header_link_is_no_longer_a_404(client, seeded):
    assert client.get(URL).status_code == 200


def test_the_client_area_comes_from_the_seed(client, seeded):
    page = ClientAreaPage.objects.get(locale__language_code="en")
    assert page.url == URL and page.live and not page.show_in_menus
    html = client.get(URL).content.decode()
    assert "How every service works" in html and "Anyone can check it" in html
    assert f'href="/en/request/?topic={page.pk}"' in html
    for path in ("/en/services/", "/en/industries/", "/en/verify/", "/en/contact/"):
        assert f'href="{path}"' in html


def test_offices_are_grouped_by_country_head_office_first(client, seeded):
    html = client.get(URL).content.decode()
    reach = html[html.index('id="offices"') :]
    assert reach.index("United Arab Emirates") < reach.index("Brazil") < reach.index("India")
    assert 'href="/en/offices/gandhidham/"' in reach and 'href="/en/offices/noida/"' in reach


def test_page_renders_without_offices(client, seeded):
    OfficePage.objects.update(live=False)
    assert client.get(URL).status_code == 200


# -- "Ask us to contact you" (Task 2) --------------------------------------------------


@pytest.fixture
def passed_captcha(monkeypatch):
    monkeypatch.setattr(spam, "verify_turnstile", lambda request: spam.Turnstile.PASSED)
    monkeypatch.setattr("zeneon_cms.notify.delivery.in_background", lambda: False)


def send_callback(client, page, **answers):
    data = {
        "step": "3",
        "action": "next",
        "topic": str(page.pk),
        "name": "Sara Ahmed",
        "email": "sara@example.com",
        "ts": "9000",
        "website": "",
        **{f"q_{key}": value for key, value in answers.items()},
    }
    return client.post("/en/request/", data, HTTP_ORIGIN="http://testserver")


def test_the_form_from_the_client_area_asks_for_the_country(client, seeded):
    page = ClientAreaPage.objects.get(locale__language_code="en")
    assert form_kind(page) == "callback"
    form = client.get(f"/en/request/?topic={page.pk}").content.decode()
    assert "Ask us to contact you" in form and "Your country" in form


def test_a_callback_from_india_reaches_the_noida_office(
    client, seeded, passed_captcha, django_capture_on_commit_callbacks
):
    page = ClientAreaPage.objects.get(locale__language_code="en")
    with django_capture_on_commit_callbacks(execute=True):
        response = send_callback(client, page, country="india")
    assert response.status_code == 303
    submission = Submission.objects.get()
    assert submission.routed_rule.name == "Noida office"
    assert submission.answers["country"] == "india"


def test_a_callback_from_another_country_reaches_the_head_office(
    client, seeded, passed_captcha, django_capture_on_commit_callbacks
):
    page = ClientAreaPage.objects.get(locale__language_code="en")
    with django_capture_on_commit_callbacks(execute=True):
        send_callback(client, page, country="other", country_other="Kenya")
    assert Submission.objects.get().routed_email == "info@ticqc.com"


# -- Share by QR code and link (Task 3) ------------------------------------------------


def test_share_block_comes_first(client, seeded):
    html = client.get(URL).content.decode()
    main = html[html.index("<main") :]
    assert main.index('id="share"') < main.index('id="sections"') < main.index('id="process"')


def test_qr_encodes_the_page_full_url(client, seeded):
    page = ClientAreaPage.objects.get(locale__language_code="en")
    assert "testserver" not in page.full_url  # the Site's root URL, not the request's host
    html = client.get(URL).content.decode()
    share = html[html.index('id="share"') : html.index('id="sections"')]
    assert 'class="share__qr"' in share and "<path" in share
    assert f">{page.full_url}<" in share
    assert "testserver" not in share


def test_the_qr_svg_is_the_url_segno_makes(seeded):
    page = ClientAreaPage.objects.get(locale__language_code="en")
    url = page.full_url
    dark = segno.make(url, error="m").svg_inline(svgclass="share__qr")
    svg = str(qr_svg(url))
    assert 'class="share__qr"' in svg and 'viewBox="0 0 37 37"' in svg and "width=" not in svg
    assert re.search(r'd="(M4 [^"]+)"', dark)[1] in svg  # the same modules as segno's code


def test_share_works_without_javascript(client, seeded):
    page = ClientAreaPage.objects.get(locale__language_code="en")
    html = client.get(URL).content.decode()
    assert f'href="https://wa.me/?text={quote(page.full_url, safe="")}"' in html
    body = quote(page.full_url, safe="")
    assert f'href="mailto:?subject=TIC%20Quality%20Control&amp;body={body}"' in html
    assert re.search(r'data-share="copy"[^>]* hidden>', html)
    assert re.search(r'data-share="native"[^>]* hidden>', html)
    assert 'src="/static/js/share' in html and 'type="module"' in html


# -- Final review fixes ----------------------------------------------------------------


def css():
    from pathlib import Path

    return Path("static/css/site.css").read_text(encoding="utf-8")


def test_hidden_share_buttons_stay_hidden():
    # .btn sets display: inline-flex, which beats the browser's [hidden] rule.
    assert ".share__actions [hidden] { display: none; }" in css()


def test_the_copied_message_stays_in_the_accessibility_tree():
    # A live region with display: none is not announced when its text arrives.
    assert ".share__done:empty" not in css()
