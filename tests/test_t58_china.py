"""T58 (D102): the Guangzhou office data from Jerry Shen (Dec 15, 2026)."""

import pytest

from apps.offices.models import OfficePage
from apps.people.models import Person

URL = "/en/offices/guangzhou/"


@pytest.fixture
def seeded(seeded_home):
    return seeded_home


def test_guangzhou_has_its_legal_entity_address_and_phone(client, seeded):
    office = OfficePage.objects.get(slug="guangzhou", locale__language_code="en")
    assert office.legal_entity == "TIC Quality Control LLC"  # the ANAB scope's name (Darya)
    assert office.address == "C008, Room 3503, 490 Tianhe Road, Tianhe District, Guangzhou"
    assert office.phone == "+86 186 2061 0710"
    assert office.email == "info@ticqc.com"  # D49, D98: one email for every office
    html = client.get(URL).content.decode()
    assert 'href="tel:+8618620610710"' in html
    assert "4970 7740" not in html and "Yuehui" not in html
    assert "wa.me" not in html  # D11: never WhatsApp in China


def test_sam_lee_is_named_on_the_guangzhou_page_with_his_email(client, seeded):
    person = Person.objects.get(
        locale__language_code="en", office__slug="guangzhou", title="Office contact"
    )
    assert person.agreed_to_be_named and person.public_name == "Sam Lee"
    html = client.get(URL).content.decode()
    people = html[html.index("office__people") :]
    assert "Sam Lee" in people and 'href="mailto:sam.lee@ticqc.cn"' in people


def test_the_office_manager_is_still_not_named(seeded):
    manager = Person.objects.get(
        locale__language_code="en", office__slug="guangzhou", title="Office manager"
    )
    assert manager.name == "[Name]" and not manager.agreed_to_be_named
