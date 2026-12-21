"""T69 (D115): Cion Karra's 25 PDFs. The Halal and CSUAS pages list their Download rows
as a part after the standards, a standard links its own PDF, About has a "Policies and
procedures" page next to Impartiality (not in the menus) and the Client area links it."""

from io import StringIO

import pytest
from django.core.management import call_command

from apps.pages.models import AboutPage, GroupPage
from apps.resources.models import Download
from apps.services.models import ServicePage
from apps.trust.models import PoliciesPage

HALAL = "/en/services/certification/halal-certification/"
CSUAS = "/en/services/certification/csuas-drone-certification/"
POLICIES = "/en/about/policies-and-procedures/"


@pytest.fixture
def seeded(seeded_home):
    return seeded_home


def html(client, url):
    response = client.get(url)
    assert response.status_code == 200, url
    return response.content.decode()


def test_every_file_is_one_download_row_with_its_page(seeded):
    assert Download.objects.count() == 26  # six before T69, twenty new rows
    by_topic = {}
    for row in Download.objects.exclude(topic=None).select_related("topic", "document"):
        assert row.document_id, row.title
        by_topic.setdefault(row.topic.slug, []).append(row.title)
    assert len(by_topic["halal-certification"]) == 6  # the reused subcontractors list too
    assert len(by_topic["csuas-drone-certification"]) == 8
    assert len(by_topic["policies-and-procedures"]) == 8  # the reused TIC-PY-02 too
    assert "Approved subcontractors (inspection and testing)" in by_topic["halal-certification"]


def test_the_halal_page_lists_its_files_after_the_standards(client, seeded):
    page = html(client, HALAL)
    assert page.index('id="standards"') < page.index('id="downloads"') < page.index('id="related"')
    assert "Policies, procedures and forms" in page  # the part and "On this page"
    assert 'href="#downloads"' in page
    for title in ("Halal audit procedure", "i-CAS Halal application form", "TIC-HAL-FS-01"):
        assert title in page
    assert "Read it (PDF)" in page  # the ICAS-Halal scheme on its Standards row


def test_the_csuas_page_lists_eight_files_and_two_standard_pdfs(client, seeded):
    page = html(client, CSUAS)
    assert page.count('class="doc dl-row"') == 8
    assert page.count("Read it (PDF)") == 2
    assert "CSUAS fee structure" in page and "Form D-1" in page


def test_a_page_with_no_rows_draws_no_downloads_part(client, seeded):
    psi = html(client, "/en/services/inspection/pre-shipment-inspection/")
    assert 'id="downloads"' not in psi


def test_the_policies_page_is_next_to_impartiality_not_in_the_menus(client, seeded):
    policies = PoliciesPage.objects.get(slug="policies-and-procedures")
    assert policies.live and not policies.show_in_menus
    page = html(client, POLICIES)
    assert page.count('class="doc dl-row"') == 8
    assert "Quality policy" in page and "TIC-PY-03" in page and "15 Jul 2026" in page
    about = html(client, "/en/about/")
    assert about.index("/en/about/impartiality/") < about.index(POLICIES)
    footer = html(client, "/en/")
    assert POLICIES not in footer


def test_the_client_area_links_the_policies_and_the_library(client, seeded):
    page = html(client, "/en/client-area/")
    assert POLICIES in page and "/en/downloads/" in page


def test_the_library_filters_by_the_new_topics_and_type(client, seeded):
    page = html(client, "/en/downloads/?topic=CSUAS")
    assert "CSUAS certification process" in page and "Quality policy" not in page
    procedures = html(client, "/en/downloads/?type=procedure")
    assert "Halal audit procedure" in procedures and "Quality policy" not in procedures


def test_the_group_companies_have_their_logo_files(seeded):
    group = GroupPage.objects.get(slug="group")
    logos = {b.value["name"]: b.value.get("logo") for b in group.companies}
    assert logos["Seacorr"] is not None and logos["LOX"] is not None


def test_a_second_seed_run_adds_the_new_links_and_pdfs_to_older_pages(seeded):
    """Staging: About and the two service pages were filled before T69."""
    about = AboutPage.objects.get(locale__language_code="en")
    raw = list(about.sections.raw_data)
    policies = PoliciesPage.objects.get(slug="policies-and-procedures").pk
    for block in raw:
        links = (block.get("value") or {}).get("links")
        if links is not None:
            block["value"]["links"] = [
                e for e in links if (e.get("value") or e).get("page") != policies
            ]
    about.sections = raw
    about.save_revision().publish()

    halal = ServicePage.objects.get(slug="halal-certification")
    parts = list(halal.parts.raw_data)
    for block in parts:
        if block["type"] == "standards":
            for entry in block["value"]["standards"]:
                (entry.get("value") or entry)["document"] = None
    halal.parts = parts
    halal.save_revision().publish()

    call_command("seed_site", stdout=StringIO(), stderr=StringIO())

    about = AboutPage.objects.get(pk=about.pk)
    pages = [
        (e.get("value") or e).get("page")
        for b in about.sections.raw_data
        for e in (b.get("value") or {}).get("links") or []
    ]
    assert pages.count(policies) == 2  # the story links and "In this section"
    halal = ServicePage.objects.get(pk=halal.pk)
    rows = [s for b in halal.parts if b.block_type == "standards" for s in b.value["standards"]]
    assert any(row["document"] for row in rows)
