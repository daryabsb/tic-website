"""T59 (D103): the Careers page with HR's answers (Roopa Chaurasia, Dec 10, 2026)."""

import re

import pytest
from zeneon_cms.contact import spam
from zeneon_cms.requests.models import RequestSchema, RoutingRule, Submission

from apps.careers.models import CareersPage, role_key
from apps.careers.roles import sync_role_question
from apps.pages.management.commands.seed_site import Command as SeedCommand
from tests.test_forms_pages import send

ROLE = "Sales Manager, Sustainability Services (West)"
PLACE = "Ahmedabad or Mumbai, India (remote)"
KEY = role_key(ROLE, PLACE)


@pytest.fixture
def seeded(seeded_home, settings, tmp_path):
    settings.STORAGES = {
        **settings.STORAGES,
        "private": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
            "OPTIONS": {"location": str(tmp_path)},
        },
    }
    return seeded_home


@pytest.fixture
def passed_captcha(monkeypatch):
    monkeypatch.setattr(spam, "verify_turnstile", lambda request: spam.Turnstile.PASSED)
    monkeypatch.setattr("zeneon_cms.notify.delivery.in_background", lambda: False)


def careers():
    return CareersPage.objects.get(locale__language_code="en")


def role_question():
    schema = RequestSchema.objects.get(topic=careers(), locale__language_code="en")
    return next(q.value for q in schema.questions if q.value["key"] == "role")


def test_the_sustainability_role_shows_with_its_place_and_summary(client, seeded):
    html = client.get("/en/about/careers/").content.decode()
    assert ROLE in html and PLACE in html and "life cycle assessment (LCA)" in html
    assert f"q_role={KEY}" in html
    assert "No role is open at the moment" not in html
    assert "TICQC" not in html  # house name rule


def test_what_we_look_for_fits_every_role(client, seeded):
    html = client.get("/en/about/careers/").content.decode()
    assert "What we look for</h2>" in html and "in an inspector" not in html
    assert "Integrity and ethics in every task" in html


def test_the_form_lists_the_open_roles_and_a_general_application(client, seeded):
    options = [(o["key"], o["label"]) for o in role_question()["options"]]
    assert options == [(KEY, f"{ROLE}, {PLACE}"), ("general", "General application")]
    page = careers()
    form = client.get(f"/en/request/?topic={page.pk}&q_role={KEY}").content.decode()
    assert "Your country" in form and "General application" in form
    chosen = rf'value="{KEY}"[^>]*checked|checked[^>]*value="{KEY}"'
    assert re.search(chosen, form)  # the role's "Apply" link chooses it


def test_a_closed_role_leaves_the_list_without_a_publish(seeded):
    page = careers()
    page.openings = [
        {
            "type": "opening",
            "value": {"title": "Old", "job_type": "contract", "closing": "2020-01-01"},
        }
    ]
    page.save()  # not published: the open form refreshes the list
    assert sync_role_question(page)
    assert [o["key"] for o in role_question()["options"]] == ["general"]
    assert not sync_role_question(page)  # nothing to write the second time


@pytest.mark.parametrize("country", ["india", "sri_lanka"])
def test_india_and_sri_lanka_applications_reach_roopa(
    client, seeded, passed_captcha, django_capture_on_commit_callbacks, country
):
    with django_capture_on_commit_callbacks(execute=True):
        send(client, careers(), role=KEY, country=country)
    submission = Submission.objects.get()
    assert submission.routed_email == "roopa.chaurasia@ticqc.in"
    assert submission.routed_to.startswith("HR ")


def test_an_application_from_china_goes_to_the_guangzhou_office(
    client, seeded, passed_captcha, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        send(client, careers(), role="general", country="china")
    submission = Submission.objects.get()
    assert submission.routed_to == "Guangzhou office"
    assert submission.routed_email == "info@ticqc.com"


def test_staging_seeds_the_test_address_not_roopas(seeded, settings):
    settings.SEED_ROUTING_EMAIL = "test@example.com"
    RoutingRule.objects.filter(name__startswith="HR India").delete()
    command = SeedCommand()
    command.reset, command.changes = False, 0
    command.seed_routing(command.load("requests.yaml")["routing"])
    assert RoutingRule.objects.get(name="HR India (applications)").email == "test@example.com"


def test_careers_is_in_the_thin_bar_the_phone_menu_and_the_client_area(client, seeded):
    html = client.get("/en/").content.decode()
    assert html.count('href="/en/about/careers/"') >= 2  # thin bar and phone menu
    client_area = client.get("/en/client-area/").content.decode()
    sections = client_area[client_area.index('id="sections"') :]
    assert 'href="/en/about/careers/"' in sections[: sections.index("</section>")]
