"""T57 (D101): the Cairo office data from Saja Ahmed and Fatma Elhadidy (Dec 2026)."""

import datetime

import pytest

from apps.offices.models import OfficePage
from apps.people.models import Person
from apps.programs.models import ProgramPage
from apps.resources.models import Download
from apps.trust.models import Accreditation

URL = "/en/offices/cairo/"
EGYPT = "egypt-certificate-of-conformity"
GOEIC_EN = "https://www.goeic.gov.eg/en/company-guide/registered-inspection-and-audit-companies/73"


@pytest.fixture
def seeded(seeded_home):
    return seeded_home


def test_cairo_has_its_legal_entity_languages_and_intro(client, seeded):
    office = OfficePage.objects.get(slug="cairo", locale__language_code="en")
    assert office.legal_entity == "TIC Quality Control For Testing Services"
    assert office.languages == "English, Arabic"
    assert office.phone == "+20 10 4431 4141"
    assert office.email == "info@ticqc.com"  # D49: the mailbox is still open (CAI-03)
    html = client.get(URL).content.decode()
    assert "TIC Quality Control For Testing Services" in html
    assert "opened on 16 July 2022" in html and "including Iraq and Libya" in html


def test_cairo_shows_a_registered_address_and_no_find_us_plate(client, seeded):
    html = client.get(URL).content.decode()
    assert "Registered address" in html and "33 Ahmed Heshmat St." in html
    assert "Find us" not in html and 'class="addr"' not in html


def test_an_office_to_visit_keeps_its_address_plate(client, seeded):
    html = client.get("/en/offices/amman/").content.decode()
    assert "Find us" in html and "Registered address" not in html


def test_cairo_has_no_office_manager(client, seeded):
    assert not Person.objects.filter(office__slug="cairo").exists()
    html = client.get("/en/about/leadership/").content.decode()
    assert "Office manager · Cairo" not in html and "Office manager · Baghdad" in html


def test_goeic_entry_date_and_english_link(client, seeded):
    goeic = Accreditation.objects.get(body="GOEIC")
    assert goeic.register_url == GOEIC_EN
    assert goeic.valid_until is None  # Fatma gave no expiry, only the October 2026 renewal
    row = Download.objects.get(title="GOEIC register entry")
    assert row.link == GOEIC_EN and row.date == datetime.date(2025, 6, 30)
    egypt = ProgramPage.objects.get(slug=EGYPT, locale__language_code="en")
    assert egypt.appointment_date == datetime.date(2025, 6, 30)
    html = client.get(egypt.url).content.decode()
    assert "30 June 2025" in html


def test_a_registered_program_says_registered_not_appointed(seeded):
    egypt = ProgramPage.objects.get(slug=EGYPT, locale__language_code="en")
    labels = [cell.label for cell in egypt.facts]
    assert "Registered" in labels and "Appointed" not in labels
