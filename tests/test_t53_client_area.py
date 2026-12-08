"""T53 (D97): the Client area page (Darya, Dec 8, 2026). A hub: share the page by QR code
and link (first on phones), the site's sections, how every service works, the offices by
country, and "Ask us to contact you" (a request routed by country)."""

import pytest

from apps.offices.models import OfficePage
from apps.pages.models import ClientAreaPage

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
