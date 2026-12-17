"""T60 (D104): the full job description of each open role; T61 (D105): HR's two numbers
(Roopa Chaurasia, Dec 17, 2026)."""

from apps.careers.models import CareersPage
from apps.pages.management.commands.seed_site import Command as SeedCommand
from tests.test_t59_careers import KEY, ROLE, careers, seeded  # noqa: F401

PATH = "/en/about/careers/"


def role_html(html: str) -> str:
    start = html.index('class="stack jobs"')
    return html[start : html.index("</div>", html.index("job__more", start))]


def test_the_role_opens_its_full_job_description_on_the_page(client, seeded):  # noqa: F811
    html = client.get(PATH).content.decode()
    role = role_html(html)
    assert "<details" in role and "Full job description" in role
    assert "Key responsibilities" in role and "Negotiate contracts and close deals" in role
    assert "TICQC" not in html  # house name rule: "TIC"
    assert f"q_role={KEY}" in role  # the Apply link still chooses the role


def test_a_role_without_a_description_shows_no_line(client, seeded):  # noqa: F811
    page = careers()
    page.openings = [{"type": "opening", "value": {"title": "Inspector", "job_type": "contract"}}]
    page.save_revision().publish()
    html = client.get(PATH).content.decode()
    assert "Inspector" in html and "Full job description" not in html


def test_the_seed_fills_an_empty_description_and_keeps_hrs_text(seeded):  # noqa: F811
    page = careers()
    rows = list(page.openings.raw_data)
    rows[0]["value"]["description"] = ""
    page.openings = rows
    page.save_revision().publish()
    command = SeedCommand()
    command.reset, command.changes = False, 0
    command.seed_form_pages(page.locale, command.load("en.yaml"))
    value = CareersPage.objects.get(pk=page.pk).openings[0].value
    assert value["title"] == ROLE and "Key responsibilities" in value["description"].source

    page = careers()
    rows = list(page.openings.raw_data)
    rows[0]["value"]["description"] = "<p>HR's own text</p>"
    page.openings = rows
    page.save_revision().publish()
    command.seed_form_pages(page.locale, command.load("en.yaml"))
    value = CareersPage.objects.get(pk=page.pk).openings[0].value
    assert value["description"].source == "<p>HR's own text</p>"


def test_hrs_two_numbers_replace_the_placeholders(client, seeded):  # noqa: F811
    """T61 (D105): Roopa Chaurasia, Dec 17, 2026: a CV is kept 6 months, a role with no
    closing date comes off after 3 months; a page with the old seed text gets them."""
    page = careers()
    page.openings_note = (
        "Openings are posted here and on LinkedIn by HR; an opening with no closing date "
        "is removed after [n] days."
    )
    page.privacy_note = "Read by HR and the hiring office; kept for [n] months (privacy policy)."
    page.save_revision().publish()
    command = SeedCommand()
    command.reset, command.changes = False, 0
    command.seed_replaced()
    html = client.get(PATH).content.decode()
    assert "removed after 3 months" in html and "kept for 6 months" in html
    assert "[n]" not in html
