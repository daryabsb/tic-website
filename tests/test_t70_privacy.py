"""T70 (D116): requests and CVs deleted on a timer, the request form's privacy line."""

from datetime import timedelta
from io import StringIO
from pathlib import Path

import pytest
from dateutil.relativedelta import relativedelta
from django.conf import settings
from django.core.management import call_command
from django.template import Context, Template
from django.test import RequestFactory
from django.utils import timezone, translation
from wagtail.models import Page
from zeneon_cms.core.models import SiteText
from zeneon_cms.requests import actions
from zeneon_cms.requests.models import Submission

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def seeded(seeded_home):
    return seeded_home


def old_request(slug: str | None, months: int) -> Submission:
    topic = Page.objects.get(slug=slug, locale__language_code="en") if slug else None
    row = Submission.objects.create(code=actions.next_code(), name="Test", locale="en", topic=topic)
    when = timezone.now() - relativedelta(months=months) - timedelta(days=1)
    Submission.objects.filter(pk=row.pk).update(created_at=when)
    return row


def test_cvs_go_after_six_months_complaints_and_quotes_stay(seeded):
    requests = settings.ZENEON_CMS["requests"]
    assert requests["retention_months_by_page_type"]["careers.CareersPage"] == 6  # D105
    assert requests["retention_months"] is None  # the CEO's number later
    old_cv = old_request("careers", 6)
    new_cv = old_request("careers", 5)
    complaint = old_request("complaints", 40)
    quote = old_request(None, 40)
    out = StringIO()
    call_command("purge_requests", stdout=out)
    assert "Deleted 1 request(s)" in out.getvalue()
    left = set(Submission.objects.values_list("pk", flat=True))
    assert left == {new_cv.pk, complaint.pk, quote.pk} and old_cv.pk not in left


def test_complaints_stay_when_the_ceo_sets_a_period(seeded, settings):
    conf = {**settings.ZENEON_CMS}
    conf["requests"] = {**conf["requests"], "retention_months": 12}
    settings.ZENEON_CMS = conf
    complaint = old_request("complaints", 40)
    quote = old_request(None, 13)
    call_command("purge_requests", stdout=StringIO())
    assert set(Submission.objects.values_list("pk", flat=True)) == {complaint.pk}
    assert not Submission.objects.filter(pk=quote.pk).exists()


def privacy_url():
    request = RequestFactory().get("/en/request/")
    with translation.override("en"):
        return Template("{% load zeneon_requests %}{% privacy_page_url %}").render(
            Context({"request": request})
        )


def test_the_privacy_line_links_the_privacy_page_only_when_it_is_live(seeded):
    line = SiteText.objects.get(locale__language_code="en").form_privacy_line
    assert line.startswith("Your details are used only to answer you.")
    assert SiteText.objects.get(locale__language_code="ar").form_privacy_line
    privacy = Page.objects.get(slug="privacy", locale__language_code="en").specific
    if privacy.live:
        privacy.unpublish()
    assert privacy_url() == ""  # a draft: the line is plain text
    privacy.save_revision().publish()
    assert privacy_url().endswith("/en/about/privacy/")


def test_staging_installs_the_daily_purge_timer():
    service = (ROOT / "deploy/staging/tic-staging-purge.service").read_text()
    assert "purge_requests" in service and "purge_lookups" in service
    deploy = (ROOT / "scripts/deploy-staging-remote.sh").read_text()
    assert deploy.count("tic-staging-purge") == 3  # install list and enable
