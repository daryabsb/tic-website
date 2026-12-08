"""T51 (D95): the India laboratory's NABL accreditation and the agri contacts that
Mikin Shah sent on Dec 7, 2026 (number verified on nabl-india.org on Dec 8)."""

import pytest

from apps.offices.models import OfficePage
from apps.people.models import Person
from apps.trust.models import Accreditation

ACCR_URL = "/en/about/accreditations/"


@pytest.fixture
def seeded(seeded_home):
    return seeded_home


def test_the_nabl_row_has_its_number_pdf_and_register(client, seeded):
    row = Accreditation.objects.get(body="NABL")
    assert row.number == "NABLT0926GJ19298" and row.status == "active"
    assert str(row.valid_until) == "2030-09-01"
    assert row.certificate_file is not None
    html = client.get(ACCR_URL).content.decode()
    assert f'id="{row.anchor}"' in html
    assert "NABLT0926GJ19298" in html and "1 Sep 2030" in html
    assert f'href="{row.certificate_href}" rel="noopener" target="_blank"' in html
    assert "Certificate and scope PDF" in html
    assert "Check it at NABL" in html


def test_nabl_has_no_mark_in_the_footer(client, seeded):
    assert not Accreditation.objects.marks().filter(body="NABL").exists()
    html = client.get("/en/").content.decode()
    assert "NABL" not in html[html.index("<footer") :]


def test_the_agri_testing_page_names_the_lab_contact_by_role(client, seeded):
    person = Person.objects.get(title="Agricultural laboratory testing, India")
    assert person.phone == "+91 95996 43756"
    assert person.email == "ambadas.dhoke@ticqc.in"
    assert not person.agreed_to_be_named  # D26: the role shows, not the name
    html = client.get("/en/services/testing/food-and-agricultural-testing/").content.decode()
    assert "Agricultural laboratory testing, India" in html
    assert 'href="tel:+919599643756"' in html and "mailto:ambadas.dhoke@ticqc.in" in html


def test_the_agri_industry_page_shows_our_lab_and_the_inspection_contact(client, seeded):
    html = client.get("/en/industries/agriculture-and-food/").content.decode()
    assert "NABL-accredited laboratory in Gandhidham" in html
    assert "[named partner laboratory, accreditation no.]" in html  # microbiology stays
    assert "+91 92117 11992" in html and "sudhir.vora@ticqc.in" in html


def test_gandhidham_has_its_legal_entity(seeded):
    office = OfficePage.objects.get(slug="gandhidham", locale__language_code="en")
    assert office.legal_entity == "TIC Quality Control Private Limited"
