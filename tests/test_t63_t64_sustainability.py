"""T63 (D107): the Sustainability hub in the top menu (Mikin and Cion, Dec 17, 2026).
T64: the 23 service pages and the hub text of Mikin's "Sustainability website content
v2.docx" (Dec 17, 2026)."""

import re

from wagtail.contrib.redirects.models import Redirect

from apps.pages.management.commands.seed_site import Command as SeedCommand
from apps.services.models import ServiceGroupPage, ServicePage, SustainabilityPage

ADVISORY = [
    "sustainability-advisory",
    "ghg-accounting-and-carbon-footprinting",
    "net-zero-and-sbti-roadmaps",
    "life-cycle-assessment",
    "sustainability-reporting-and-disclosure",
    "ecovadis-advisory-and-readiness",
    "responsible-supply-chain",
    "iso-20400-sustainable-procurement",
    "cbam-readiness",
    "resource-efficiency-and-circularity",
    "edge-green-building-advisory",
    "ppwr-advisory",
    "eudr-readiness",
    "climate-risk-and-ifrs-s2",
    "water-stewardship",
    "epr-and-carbon-market",
]
ASSURANCE = [
    "aa1000-sustainability-assurance",
    "ghg-data-verification",
    "esg-assurance-and-verification",
    "carbon-footprint-and-claims-review",
    "environmental-data-verification",
    "social-and-ethical-audits",
    "iso-26000-due-diligence",
]
SLUGS = ADVISORY + ASSURANCE


def nav_labels(html: str) -> list[str]:
    start = html.index('class="hdr__nav"')
    nav = html[start : html.index("</nav>", start)]
    return re.findall(r'<a href="[^"]*"[^>]*>([^<]+)</a>', nav)


def run_seed() -> SeedCommand:
    command = SeedCommand()
    command.reset, command.changes = False, 0
    command.seed_language("en")
    return command


def test_sustainability_is_in_the_menu_after_coc_programs(client, seeded_home):
    labels = nav_labels(client.get("/en/").content.decode())
    assert labels.index("Sustainability") == labels.index("CoC Programs") + 1


def test_the_hub_has_a_tile_with_an_icon_and_name_for_each_service(client, seeded_home):
    html = client.get("/en/sustainability/").content.decode()
    tiles = re.findall(r'<a class="ct ct--esg" href="([^"]+)">(.*?)</a>', html, re.S)
    assert [href.rstrip("/").rsplit("/", 1)[1] for href, _ in tiles] == SLUGS
    assert all('class="ct__icon"' in body and 'class="ct__t"' in body for _, body in tiles)
    icons = [re.search(r"<svg[^>]*>(.*?)</svg>", body, re.S).group(1) for _, body in tiles]
    assert len(set(icons)) == len(SLUGS)  # one icon per service
    assert "Advisory: we help you build it" in html and "Assurance: we help you prove it" in html


def test_the_pages_are_live_with_the_v2_text(client, seeded_home):
    for slug in SLUGS:
        page = ServicePage.objects.get(slug=slug, locale__language_code="en")
        assert page.live, slug
        html = client.get(page.url).content.decode()
        assert "How we work" in html or "How an engagement runs" in html, slug
        assert "Request a proposal" in html, slug
        assert "Talk to our sustainability team" in html and "Talk to an inspector" not in html
        assert 'class="photo sample"' not in html, slug  # no grey plate (D79)


def test_the_accreditation_wording_is_exact(client, seeded_home):
    """AA1000 is the one licence; everything else says independent, non-accredited. The
    mock's "22 countries" is not used; house words."""
    pages = [client.get("/en/sustainability/").content.decode()]
    pages += [
        client.get(ServicePage.objects.get(slug=s, locale__language_code="en").url).content.decode()
        for s in SLUGS
    ]
    hub = pages[0]
    assert "AccountAbility-licensed AA1000 Assurance Provider" in hub
    assert "non-accredited services unless expressly stated" in hub
    aa1000 = pages[1 + SLUGS.index("aa1000-sustainability-assurance")]
    assert "licence 001-229" in aa1000 and "TIC Quality Control Pvt Ltd" in aa1000
    assert "non-accredited" in pages[1 + SLUGS.index("ghg-data-verification")]
    assert "not an accredited CBAM verifier" in pages[1 + SLUGS.index("cbam-readiness")]
    for html in pages:
        assert "22 countries" not in html
        assert "TICQC" not in html and "TIC QC" not in html and "programme" not in html


def test_the_services_card_and_the_old_addresses_go_to_the_hub(client, seeded_home):
    group = ServiceGroupPage.objects.get(group="sustainability", locale__language_code="en")
    hub = SustainabilityPage.objects.get(locale__language_code="en")
    assert group.title == "Sustainability"  # the breadcrumb of the pages
    assert group.see_also_id == hub.pk
    assert Redirect.objects.get(old_path="/sustainability").redirect_page_id == hub.pk
    retired = "/en/services/sustainability/integrated-sustainability-solutions"
    assert Redirect.objects.get(old_path=retired).redirect_page_id == hub.pk


def test_a_retired_seed_page_goes_offline(seeded_home):
    group = ServiceGroupPage.objects.get(group="sustainability", locale__language_code="en")
    slug = "integrated-sustainability-solutions"
    page = ServicePage(title="Integrated sustainability solutions", slug=slug)
    group.add_child(instance=page)
    page.save_revision().publish()
    run_seed()
    assert not ServicePage.objects.get(pk=page.pk).live


def test_an_older_seed_page_takes_the_new_text_once(seeded_home):
    page = ServicePage.objects.get(slug="sustainability-advisory", locale__language_code="en")
    page.intro = "Older seed text"
    page.title = "ESG advisory"
    page.save_revision().publish()
    run_seed()
    page = ServicePage.objects.get(pk=page.pk)
    assert page.title == "ESG strategy and governance"
    assert page.intro.startswith("Turn scattered initiatives")
    assert run_seed().changes == 0  # the second run changes nothing


def test_an_older_seed_hub_takes_the_new_text_once(seeded_home):
    hub = SustainabilityPage.objects.get(locale__language_code="en")
    hub.intro = "From ESG ambition to measurable business value"
    hub.separation_note = "Older note"
    hub.save_revision().publish()
    run_seed()
    hub = SustainabilityPage.objects.get(pk=hub.pk)
    assert hub.intro.startswith("Practical, credible and independent")
    assert hub.separation_note.startswith("Please note")
    assert len(hub.sections) == 2 and len(hub.sections[0].value["tiles"]) == 16
    assert run_seed().changes == 0


def test_an_editors_text_is_kept(seeded_home, admin_user):
    page = ServicePage.objects.get(slug="life-cycle-assessment", locale__language_code="en")
    page.intro = "An editor's own text"
    page.save_revision(user=admin_user).publish()
    hub = SustainabilityPage.objects.get(locale__language_code="en")
    hub.intro = "An editor's hub text"
    hub.save_revision(user=admin_user).publish()
    run_seed()
    assert ServicePage.objects.get(pk=page.pk).intro == "An editor's own text"
    assert SustainabilityPage.objects.get(pk=hub.pk).intro == "An editor's hub text"


def test_the_india_sustainability_team_is_the_contact(client, seeded_home):
    """T67: Darya, Dec 17, 2026 (option A); the India team serves all of TIC (Mikin)."""
    for slug in SLUGS:
        page = ServicePage.objects.get(slug=slug, locale__language_code="en")
        html = client.get(page.url).content.decode()
        assert "Sustainability team" in html and "+91 926 660 6587" in html, slug
        assert "mailto:info@ticqc.in" in html and "[Named contact]" not in html, slug


def test_a_blank_contact_gets_the_team_once(seeded_home):
    page = ServicePage.objects.get(slug="cbam-readiness", locale__language_code="en")
    parts = list(page.parts.raw_data)
    for block in parts:
        if block["type"] == "contact":
            block["value"]["person"] = None
    page.parts = parts
    page.save_revision().publish()
    run_seed()
    page = ServicePage.objects.get(pk=page.pk)
    contact = next(b for b in page.parts if b.block_type == "contact")
    assert contact.value["person"].title == "Sustainability team"
    assert run_seed().changes == 0
