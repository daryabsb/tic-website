"""T22: Accreditations table and policy pages (master plan 03; proposal 01 §5.6; designs
B-Accreditations, B-Impartiality; D51)."""

import pytest
from django.core.exceptions import ValidationError

from apps.trust.models import Accreditation, ContentPage, content_page_problems

ACCR_URL = "/en/about/accreditations/"


@pytest.fixture
def seeded(seeded_home):
    return seeded_home


def test_the_table_shows_the_five_verified_rows_only(client, seeded):
    hidden = Accreditation.objects.create(
        body="EIAC",
        standard_or_scheme="ISO/IEC 17020",
        entity_and_sites="[entity]",
        status="active",
    )
    html = client.get(ACCR_URL).content.decode()
    rows = list(Accreditation.objects.public().values_list("body", flat=True))
    assert rows == ["ANAB", "GOEIC", "COSQC", "TIC Council", "GAFTA"]
    for body in rows:
        assert f"<b>{body}</b>" in html
    assert html.count("<tr>") == 1 + 5  # the head row and five rows
    assert hidden.body not in html
    assert "AI-3314" in html and "17 Oct 2028" in html
    assert "No public list" in html  # COSQC has no register
    assert "[date]" in html  # never checked yet


def test_footer_marks_match_the_permitted_marks(client, seeded):
    marks = list(Accreditation.objects.marks().values_list("body", flat=True))
    assert marks == ["ANAB", "GOEIC", "TIC Council"]
    html = client.get("/en/").content.decode()
    footer = html[html.index("<footer") :]
    for mark in Accreditation.objects.marks():
        # T44, D87: the mark links to its block on our page, not to the body's site.
        assert f'href="{ACCR_URL}#{mark.anchor}"' in footer and mark.mark_line in footer
        assert f'href="{mark.register_url}"' not in footer
    assert "GAFTA" not in footer and "COSQC" not in footer
    # The symbols TIC showed on ticqc.ae; GOEIC has none and keeps its name.
    assert 'alt="ANAB"' in footer and 'alt="TIC Council"' in footer
    assert "<b>GOEIC</b>" in footer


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
