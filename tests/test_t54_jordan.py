"""T54 (D98): the Amman office data from Moath Al Masarweh (Dec 8, 2026)."""

import pytest

from apps.offices.models import OfficePage
from apps.people.models import Person

URL = "/en/offices/amman/"


@pytest.fixture
def seeded(seeded_home):
    return seeded_home


def test_amman_has_its_legal_entity_and_phone(client, seeded):
    office = OfficePage.objects.get(slug="amman", locale__language_code="en")
    assert office.legal_entity == "TIC Quality Control LLC"
    assert office.phone == "+962 77 999 2000"
    assert office.email == "info@ticqc.com"  # D49, Darya 2A: one email for every office
    html = client.get(URL).content.decode()
    assert 'href="tel:+962779992000"' in html and "7999 6000" not in html


def test_moath_is_named_on_the_amman_page_with_his_email(client, seeded):
    person = Person.objects.get(locale__language_code="en", office__slug="amman")
    assert person.agreed_to_be_named and person.public_name == "Moath Al Masarweh"
    html = client.get(URL).content.decode()
    people = html[html.index("office__people") :]
    assert "Moath Al Masarweh" in people and "Business Development Manager" in people
    assert 'href="mailto:moath.yassin@ticqc.com"' in people


def test_a_person_not_agreed_shows_no_email(client, seeded):
    person = Person.objects.get(locale__language_code="en", office__slug="amman")
    person.agreed_to_be_named = False
    person.save()
    assert "moath.yassin@ticqc.com" not in client.get(URL).content.decode()
