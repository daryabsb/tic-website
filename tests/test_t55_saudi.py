"""T55 (D99): the Riyadh office data from Hanan Rehman (Dec 8, 2026)."""

import pytest

from apps.offices.models import OfficePage

URL = "/en/offices/riyadh/"


@pytest.fixture
def seeded(seeded_home):
    return seeded_home


def test_riyadh_has_its_legal_entity_and_phone(client, seeded):
    office = OfficePage.objects.get(slug="riyadh", locale__language_code="en")
    assert office.legal_entity == "TIC Quality Control Company for Inspection"
    assert office.phone == "+966 54 155 9151"
    assert office.address == "7069 Khalid bin Al Walid St., King Faisal District, Riyadh 13215"
    assert office.email == "info@ticqc.com"  # D49, D98: one email for every office
    html = client.get(URL).content.decode()
    assert 'href="tel:+966541559151"' in html and "169 0992" not in html


def test_nobody_is_named_in_riyadh_before_the_director_agrees(client, seeded):
    assert "hanan" not in client.get(URL).content.decode().lower()
