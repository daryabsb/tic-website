"""T63 (D107): the Sustainability hub in the top menu and the eight service pages of the
India team's ESG brochures (Mikin and Cion, Dec 17, 2026)."""

import re

from wagtail.contrib.redirects.models import Redirect

from apps.pages.management.commands.seed_site import Command as SeedCommand
from apps.services.models import ServiceGroupPage, ServicePage, SustainabilityPage

SLUGS = [
    "sustainability-advisory",
    "esg-assurance-and-verification",
    "sustainability-reporting-and-disclosure",
    "ghg-accounting-and-carbon-footprinting",
    "life-cycle-assessment",
    "iso-26000-due-diligence",
    "ecovadis-advisory-and-readiness",
    "integrated-sustainability-solutions",
]


def nav_labels(html: str) -> list[str]:
    start = html.index('class="hdr__nav"')
    nav = html[start : html.index("</nav>", start)]
    return re.findall(r'<a href="[^"]*"[^>]*>([^<]+)</a>', nav)


def test_sustainability_is_in_the_menu_after_coc_programs(client, seeded_home):
    labels = nav_labels(client.get("/en/").content.decode())
    assert labels.index("Sustainability") == labels.index("CoC Programs") + 1


def test_the_hub_has_a_tile_with_an_icon_and_name_for_each_service(client, seeded_home):
    html = client.get("/en/sustainability/").content.decode()
    tiles = re.findall(r'<a class="ct ct--esg" href="([^"]+)">(.*?)</a>', html, re.S)
    assert [href.rstrip("/").rsplit("/", 1)[1] for href, _ in tiles] == [
        SLUGS[0],
        SLUGS[2],
        SLUGS[3],
        SLUGS[4],
        SLUGS[6],
        SLUGS[7],
        SLUGS[1],
        SLUGS[5],
    ]
    assert all('class="ct__icon"' in body and 'class="ct__t"' in body for _, body in tiles)
    assert "Assurance and verification support" in html
    assert "never reviews data that our advisory team prepared" in html


def test_the_eight_pages_are_live_with_the_brochure_text(client, seeded_home):
    for slug in SLUGS:
        page = ServicePage.objects.get(slug=slug, locale__language_code="en")
        assert page.live, slug
        html = client.get(page.url).content.decode()
        assert "Our key services" in html and "Our approach" in html, slug
        assert "Value we create" in html and "Standards and frameworks" in html, slug
        assert "Talk to our sustainability team" in html and "Talk to an inspector" not in html


def test_nothing_waits_for_mikin_and_cion_is_shown(client, seeded_home):
    """Until they answer (accreditation, contact, photos): no brochure phone or email,
    no unqualified "verification" service name, no "across India", no "leading"."""
    pages = [client.get("/en/sustainability/").content.decode()]
    pages += [
        client.get(ServicePage.objects.get(slug=s, locale__language_code="en").url).content.decode()
        for s in SLUGS
    ]
    for html in pages:
        assert "926 660 6587" not in html and "info@ticqc.in" not in html
        assert "across India" not in html and "leading" not in html.lower()
        assert "TICQC" not in html
    assurance = pages[1 + SLUGS.index("esg-assurance-and-verification")]
    names = re.findall(r"<li><b>([^<]+)\.</b>", assurance)
    assert names and all("support" in n or "audit" in n or "due diligence" in n for n in names)


def test_the_services_card_and_the_old_address_go_to_the_hub(client, seeded_home):
    group_title = ServiceGroupPage.objects.get(group="sustainability", locale__language_code="en")
    assert group_title.title == "Sustainability"  # the breadcrumb of the eight pages
    hub = SustainabilityPage.objects.get(locale__language_code="en")
    group = ServiceGroupPage.objects.get(group="sustainability", locale__language_code="en")
    assert group.see_also_id == hub.pk
    assert Redirect.objects.get(old_path="/sustainability").redirect_page_id == hub.pk


def test_an_older_seed_page_takes_the_brochure_text_once(seeded_home):
    page = ServicePage.objects.get(slug="sustainability-advisory", locale__language_code="en")
    page.intro = "Older seed text"
    page.title = "Sustainability advisory (ESG, GHG accounting)"
    page.save_revision().publish()
    command = SeedCommand()
    command.reset, command.changes = False, 0
    command.seed_language("en")
    page = ServicePage.objects.get(pk=page.pk)
    assert page.title == "ESG advisory" and page.intro.startswith("Strategy, measurement")
    command.changes = 0
    command.seed_language("en")
    assert command.changes == 0  # the second run changes nothing


def test_an_editors_text_is_kept(seeded_home, admin_user):
    page = ServicePage.objects.get(slug="life-cycle-assessment", locale__language_code="en")
    page.intro = "An editor's own text"
    page.save_revision(user=admin_user).publish()
    command = SeedCommand()
    command.reset, command.changes = False, 0
    command.seed_language("en")
    assert ServicePage.objects.get(pk=page.pk).intro == "An editor's own text"
