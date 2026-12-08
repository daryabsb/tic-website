"""T22: Accreditations table and policy pages (master plan 03; proposal 01 §5.6; designs
B-Accreditations, B-Impartiality; D51)."""

import pytest
from django.core.exceptions import ValidationError

from apps.trust.models import Accreditation, ContentPage, content_page_problems

ACCR_URL = "/en/about/accreditations/"


@pytest.fixture
def seeded(seeded_home):
    return seeded_home


BODIES = [
    "ANAB",
    "GOEIC",
    "COSQC",
    "TIC Council",
    "GAFTA",
    "NABL",  # T51 (D95)
    "SAAC",
    "ISO 9001",
    "ISO 14001",
    "ISO 45001",
]


def test_the_page_shows_the_verified_rows_only_and_no_table(client, seeded):
    hidden = Accreditation.objects.create(
        body="EIAC",
        standard_or_scheme="ISO/IEC 17020",
        entity_and_sites="[entity]",
        status="active",
    )
    html = client.get(ACCR_URL).content.decode()
    rows = list(Accreditation.objects.public().values_list("body", flat=True))
    assert rows == BODIES
    assert hidden.body not in html  # T46: EIAC is withdrawn (the ISO officer)
    # T46 (D89, Mikin Shah): no table, rule list or marks list; the blocks keep the facts.
    assert "<table" not in html and "Our rule" not in html
    assert "Marks we are permitted to show" not in html and "[date]" not in html
    assert "AI-3314" in html and "17 Oct 2028" in html
    assert "No public list" in html  # COSQC has no register
    assert "TIC Quality Control Private Limited, India" in html  # GAFTA: what it covers


def test_the_saac_and_iso_certificates(client, seeded):
    html = client.get(ACCR_URL).content.decode()
    saac = Accreditation.objects.get(body="SAAC")
    assert saac.number == "N-P-00129" and saac.status == "active"
    assert str(saac.valid_until) == "2029-08-11"
    assert saac.certificate_file is not None
    assert 'href="https://saac.gov.sa/en/accredited-bodies/?appid=n-p-00129"' in html
    for body, number in (
        ("ISO 9001", "KAQM202409114"),
        ("ISO 14001", "KAEM202409080"),
        ("ISO 45001", "KAOH202409083"),
    ):
        row = Accreditation.objects.get(body=body)
        assert row.number == number and row.status == "certified"
        assert row.certificate_file is not None and row.certificate_href in html
        assert f"cid={number}" in row.register_url and row.register_url in html
    assert "Check it at KVQA" in html and "Check it at SAAC" in html
    assert html.count("Certified ·") == 3
    # T49 (D93): the register link and the PDF open in a new tab; TIC stays open.
    assert (
        'href="https://saac.gov.sa/en/accredited-bodies/?appid=n-p-00129" '
        'rel="noopener" target="_blank"' in html
    )
    assert f'href="{saac.certificate_href}" rel="noopener" target="_blank"' in html


def test_footer_marks_match_the_permitted_marks(client, seeded):
    marks = list(Accreditation.objects.marks().values_list("body", flat=True))
    assert marks == ["ANAB", "GOEIC", "TIC Council", "ISO 9001"]
    html = client.get("/en/").content.decode()
    footer = html[html.index("<footer") :]
    for mark in Accreditation.objects.marks():
        # T44, D87: the mark links to its block on our page, not to the body's site.
        assert f'href="{ACCR_URL}#{mark.anchor}"' in footer and mark.mark_line in footer
        assert f'href="{mark.register_url}"' not in footer
    assert "GAFTA" not in footer and "COSQC" not in footer
    assert "SAAC" not in footer  # SAAC A-02-11 §6.2: waits for the ISO officer (D89)
    # The symbols TIC showed on ticqc.ae; GOEIC and ISO have none and keep a name.
    assert 'alt="ANAB"' in footer and 'alt="TIC Council"' in footer
    assert "<b>GOEIC</b>" in footer
    assert "ISO 9001 · 14001 · 45001" in footer  # one ISO plate (T46, Darya 1A)


def test_each_public_row_has_a_block_with_its_meaning_and_register_link(client, seeded):
    html = client.get(ACCR_URL).content.decode()
    for row in Accreditation.objects.public():
        assert f'id="{row.anchor}"' in html
        assert row.about and row.about[:40] in html
        if row.register_url:
            assert f'href="{row.register_url}"' in html
    assert [r.anchor for r in Accreditation.objects.public()] == [
        "anab",
        "goeic",
        "cosqc",
        "tic-council",
        "gafta",
        "nabl",
        "saac",
        "iso-9001",
        "iso-14001",
        "iso-45001",
    ]
    assert Accreditation.objects.get(body="ANAB").symbol_image is not None
    assert Accreditation.objects.get(body="GOEIC").symbol_image is None


def test_the_home_proof_strip_links_to_our_page(client, seeded):
    html = client.get("/en/").content.decode()
    strip = html[
        html.index('class="fb fb--proof"') : html.index("</section>", html.index("fb--proof"))
    ]
    for body in ("ANAB", "GOEIC", "COSQC", "TIC Council"):
        row = Accreditation.objects.get(body=body)
        assert f'href="{ACCR_URL}#{row.anchor}"' in strip
    assert "anab.ansi.org" not in strip and "tic-council.org" not in strip
    assert "What it means" in strip


def test_a_mark_needs_a_register_link():
    row = Accreditation(
        body="X",
        standard_or_scheme="Y",
        entity_and_sites="Z",
        status="active",
        is_public=True,
        show_mark=True,
    )
    with pytest.raises(ValidationError):
        row.clean()


def test_policy_pages_with_their_facts_are_live(client, seeded):
    for slug, code in (
        ("impartiality", "TIC-IMS-IMP-A-25-10"),
        ("certificate-and-logo-use", "TIC-UCM-01"),
    ):
        page = ContentPage.objects.get(slug=slug, locale__language_code="en")
        assert page.live and page.pdf and page.document_owner
        html = client.get(page.url).content.decode()
        assert code in html and page.pdf.url in html
        assert 'href="#s1"' in html
    html = client.get("/en/about/impartiality/").content.decode()
    assert "TIC-PY-02" in html  # the India entity's policy as the second PDF
    assert "QULAITY" not in html


def test_policy_pages_without_their_facts_stay_drafts(client, seeded):
    for slug in ("subcontracting", "privacy", "terms"):
        page = ContentPage.objects.get(slug=slug, locale__language_code="en")
        assert not page.live, slug
        assert client.get(f"/en/about/{slug}/").status_code == 404


def test_publish_rule_names_the_missing_facts():
    problems = content_page_problems({"document_code": "TIC-X", "version": "Issue 0"})
    assert set(problems) == {"effective_date", "document_owner"}


def test_about_and_home_link_to_the_trust_pages(client, seeded):
    about = client.get("/en/about/").content.decode()
    for path in ("accreditations", "impartiality", "certificate-and-logo-use"):
        assert f'href="/en/about/{path}/"' in about
    assert 'href="/en/about/subcontracting/"' not in about  # a draft
    assert 'href="/en/about/accreditations/"' in client.get("/en/").content.decode()
