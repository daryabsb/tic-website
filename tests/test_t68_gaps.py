"""T68 (D112): a "[ ]" placeholder that is still open is not shown on the live site.

The smallest whole unit that holds one is left out, a part left with nothing is not drawn,
and the Wagtail preview still shows it. ``SITE_HIDE_GAPS`` turns hiding on (the test
settings show the gaps, as the preview does, for the tests of each page type).
"""

import re
from types import SimpleNamespace

import pytest
from django.template import Context, Template
from django.test import override_settings

from apps.pages.gaps import has_gap, hiding, strip_gap_blocks
from scripts.gap_check import EXTRA_PATHS, find_gaps

pytestmark = pytest.mark.django_db

hide = override_settings(SITE_HIDE_GAPS=True)


def _render(source, request=None, **values):
    return Template("{% load tic %}" + source).render(Context({"request": request, **values}))


def test_has_gap_finds_placeholders_only():
    assert has_gap("Last updated: [date] · Baghdad office")
    assert has_gap("[Two sentences.]") and has_gap("Within [n] working days")
    assert has_gap("Founded in [2020]")
    assert not has_gap('["a", "b"]') and not has_gap("[]") and not has_gap("[ ]")
    assert not has_gap("{% if x %}[{{ y }}]{% endif %}") and not has_gap("")


def test_strip_gap_blocks_drops_paragraphs_and_items_with_a_gap():
    html = "<p>Tell us at [email]. Thanks.</p><p>Kept.</p><ul><li>[examples]</li></ul>"
    assert strip_gap_blocks(html) == "<p>Kept.</p>"


def test_hiding_is_off_in_the_preview_and_by_the_setting():
    with hide:
        assert hiding(None) and hiding(SimpleNamespace())
        assert not hiding(SimpleNamespace(is_preview=True))
    with override_settings(SITE_HIDE_GAPS=False):
        assert not hiding(None)


def test_gapunit_and_gapgroup():
    source = (
        "{% gapgroup %}<h2>Q</h2>{% for v in values %}{% gapunit %}<i>{{ v }}</i>"
        "{% endgapunit %}{% endfor %}{% endgapgroup %}"
    )
    with hide:
        assert _render(source, values=["[n]", "ok"]) == "<h2>Q</h2><i>ok</i>"
        assert _render(source, values=["[n]", "[date]"]) == ""
        assert "[n]" in _render(source, SimpleNamespace(is_preview=True), values=["[n]"])
    with override_settings(SITE_HIDE_GAPS=False):
        assert "[n]" in _render(source, values=["[n]"])


def test_address_loses_only_the_placeholder_part():
    source = "{% without_gap_parts a as b %}{{ b }}"
    with hide:
        assert _render(source, a="272B/2/1 High Level Road, Maharagama, [postal code]") == (
            "272B/2/1 High Level Road, Maharagama"
        )


def _live_english_urls():
    from wagtail.models import Page

    urls = []
    for page in Page.objects.live().public().filter(depth__gt=1).specific():
        url = page.get_url()
        if url and url.startswith("/en/"):
            urls.append(url)
    return sorted(set(urls))


@hide
def test_no_live_english_page_shows_a_placeholder(client, seeded_home):
    """Every live English page, its head, its attributes and its JSON-LD included, by
    the launch-day check (``scripts/gap_check.py``), not by the site's own rule."""
    urls = _live_english_urls() + EXTRA_PATHS + ["/en/search/?q=certificate", "/sitemap.xml"]
    assert len(urls) > 40
    found = {}
    for url in urls:
        response = client.get(url)
        assert response.status_code == 200, url
        lines = find_gaps(response.content.decode())
        if lines:
            found[url] = lines
    if found:
        pytest.fail("\n".join(f"{url}: {line}" for url, lines in found.items() for line in lines))


@hide
def test_a_part_of_gaps_only_is_not_drawn_nor_listed(client, seeded_home):
    html = client.get("/en/services/inspection/pre-shipment-inspection/").content.decode()
    # The three seeded answers are all placeholders: no questions part, no "On this page" row.
    assert 'id="qa"' not in html and 'href="#qa"' not in html
    # The numbers of the parts that are drawn follow on, with no hole.
    numbers = [int(n) for n in re.findall(r'<span class="num">(\d\d) ·', html)]
    assert numbers == list(range(1, len(numbers) + 1))
    assert "Last reviewed" not in html


@hide
def test_iraq_table_has_no_column_of_placeholders(client, seeded_home):
    html = client.get("/en/programs/iraq-certificate-of-conformity/").content.decode()
    table = html.split('id="who_must_comply"')[1].split("</section>")[0]
    # Every standard is a placeholder: no column. One row has examples: the column stays,
    # the other rows show a dash.
    assert ">Product group<" in table and ">Examples<" in table
    assert ">Standard<" not in table
    assert "Automotive components, tires and related products" in table
    assert "<td>—</td>" in table


@hide
def test_leadership_shows_no_unnamed_person(client, seeded_home):
    html = client.get("/en/about/leadership/").content.decode()
    assert not find_gaps(html)


def test_preview_shows_the_placeholders(client, seeded_home):
    from apps.services.models import ServicePage

    page = ServicePage.objects.get(slug="pre-shipment-inspection", locale__language_code="en")
    with hide:
        live = client.get(page.url).content.decode()
        response = page.make_preview_request()
        preview = response.render().content.decode()
    assert "[Named contact]" not in live
    assert "[Named contact]" in preview


@hide
def test_a_filled_review_date_stays_when_the_owner_is_open(client, seeded_home):
    import datetime

    from apps.services.models import ServicePage

    page = ServicePage.objects.get(slug="pre-shipment-inspection", locale__language_code="en")
    for block in page.parts:
        if block.block_type == "reviewed":
            block.value["date"] = datetime.date(2026, 11, 11)
    page.save_revision().publish()
    html = client.get(page.url).content.decode()
    line = html.split('class="meta reviewed">')[1].split("</p>")[0]
    assert "Last reviewed 11 Nov 2026" in line and "Owned by" not in line
