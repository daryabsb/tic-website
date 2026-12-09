"""T56 (D100): Mikin Shah's answers to the open India points (Dec 9, 2026)."""

import pytest

from apps.offices.models import OfficePage
from apps.people.models import Person
from apps.trust.models import Accreditation

AGRI_URL = "/en/industries/agriculture-and-food/"


@pytest.fixture
def seeded(seeded_home):
    return seeded_home


def test_gandhidham_has_its_phone_and_keeps_its_address(client, seeded):
    office = OfficePage.objects.get(slug="gandhidham", locale__language_code="en")
    assert office.phone == "+91 92178 46314"
    assert office.address.startswith("2nd Floor, Saraswati Avenue 1")
    html = client.get(office.url).content.decode()
    assert 'href="tel:+919217846314"' in html
    assert "gadhvi" not in html.lower()  # D26: the number shows, not the person


def test_the_two_agri_contacts_are_named(client, seeded):
    person = Person.objects.get(title="Agricultural laboratory testing, India")
    assert person.name == "Ambadas Dhoke" and person.agreed_to_be_named
    html = client.get("/en/services/testing/food-and-agricultural-testing/").content.decode()
    assert "Ambadas Dhoke" in html
    assert "Sudhir Vora, agri inspection, India" in client.get(AGRI_URL).content.decode()


def test_no_partner_laboratory_is_promised_by_name(client, seeded):
    html = client.get(AGRI_URL).content.decode()
    assert "microbiological, through third-party laboratories" in html
    assert "named partner laboratory" not in html


def test_gafta_is_an_approved_superintendent_with_its_number(client, seeded):
    row = Accreditation.objects.get(body="GAFTA")
    assert row.status == "approved" and row.number == "1298985"
    assert row.register_url.endswith("approved-company-profile?id=C1298985")
    assert not row.show_mark
    html = client.get("/en/about/accreditations/").content.decode()
    assert "1298985" in html and "id=C1298985" in html
