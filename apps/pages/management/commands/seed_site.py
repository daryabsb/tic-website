"""``python manage.py seed_site``: the content seed (master plan 02, D15).

Reads ``seed/site.yaml`` (language-neutral site settings), ``seed/en.yaml`` (the page
copy, in the default language), ``seed/<lang>.yaml`` for another language (the pages that
are translated first and their text, T29), ``seed/redirects.csv`` (old path, new path;
master plan 10) and ``seed/requests.yaml`` (the request questions and the routing rules,
T17).
Gate 0 seeds the site settings, the home page and the redirects; the other page
types join their tickets. ``seed/offices.yaml`` holds the fourteen office rows; T20
loads them when ``OfficePage`` exists.

Idempotent and safe over editors' work (as the Zeneonix seed, D30 there): rows are
matched by slug; blank fields are filled, nothing else is changed; a second run changes
nothing and says so. ``--reset`` overwrites the seeded fields (staging only).
"""

from __future__ import annotations

import csv
import datetime
import json
import re
import uuid
from pathlib import Path

import yaml
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files import File
from django.core.management.base import BaseCommand
from django.core.validators import validate_email
from django.db import models, transaction
from wagtail.contrib.redirects.models import Redirect
from wagtail.documents import get_document_model
from wagtail.images import get_image_model
from wagtail.models import Locale, Page
from zeneon_cms.core.locales import ensure_locales, seed_page_translation
from zeneon_cms.core.models import SiteSettings, SiteText
from zeneon_cms.requests.models import RequestSchema, RoutingCondition, RoutingRule

from apps.backoffice.roles import ensure_roles
from apps.careers.models import CareersPage
from apps.careers.roles import sync_role_question
from apps.industries.models import IndustryIndexPage, IndustryPage
from apps.news.models import NewsIndexPage, NewsPage
from apps.offices.access import setup_office
from apps.offices.models import ContactPage, OfficeIndexPage, OfficePage
from apps.offices.seed import create_office, fill_office, office_rows
from apps.pages import translated
from apps.pages.models import AboutPage, ClientAreaPage, GroupPage, HomePage, LeadershipPage
from apps.pages.streams import put_in_editor_form
from apps.people.models import Person
from apps.programs.models import ProgramIndexPage, ProgramPage, RegulatoryUpdatesPage
from apps.resources.models import Download, DownloadsPage, QAPage, ResourcesPage
from apps.services.models import FACT_FIELDS as SERVICE_FACT_FIELDS
from apps.services.models import (
    ServiceGroupPage,
    ServiceIndexPage,
    ServicePage,
    SustainabilityPage,
)
from apps.training.models import CoursePage, TrainingIndexPage
from apps.trust.models import (
    CONTENT_PAGE_REQUIRED,
    Accreditation,
    AccreditationsPage,
    ComplaintsPage,
    ContentPage,
    PoliciesPage,
)
from apps.verify.models import VerifyPage

SEED_DIR = Path(settings.BASE_DIR) / "seed"

HOME_FIELDS = (
    "seo_title",
    "search_description",
    "hero_eyebrow",
    "hero_heading",
    "hero_sentence",
    "hero_caption",
)


class Command(BaseCommand):
    help = "Seed site settings and page copy from seed/*.yaml (fills blanks only)."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="overwrite seeded fields")
        parser.add_argument("--language", default=None, help="one language code only")

    def handle(self, *args, **options):
        self.reset = options["reset"]
        self.changes = 0
        ensure_locales()
        with transaction.atomic():
            self.seed_settings()
            codes = [options["language"]] if options["language"] else self.languages()
            default = settings.LANGUAGE_CODE
            if default in codes:
                self.seed_language(default)
                self.seed_replaced()
                self.seed_editor_form()
            self.translated = [code for code in codes if code != default]
            for code in self.translated:
                self.seed_translation(code)
            self.seed_site_text()
            self.seed_requests()
            self.seed_redirects()
            self.changes += ensure_roles()  # groups and workflows (T24, D54)
        self.stdout.write(f"seed_site: {self.changes} change(s)")

    # -- helpers --------------------------------------------------------------------

    def languages(self) -> list[str]:
        return [code for code, _name in settings.LANGUAGES if (SEED_DIR / f"{code}.yaml").exists()]

    def load(self, name: str) -> dict:
        path = SEED_DIR / name
        if not path.exists():
            return {}
        with path.open(encoding="utf-8") as handle:
            return yaml.safe_load(handle) or {}

    def fill(self, obj, field: str, value) -> bool:
        """Set ``field`` when blank (or always with --reset). True when it changed."""
        current = getattr(obj, field)
        blank = current in (None, "", [])
        if value in (None, "") or (not blank and not self.reset) or current == value:
            return False
        setattr(obj, field, value)
        self.changes += 1
        return True

    # -- site settings --------------------------------------------------------------

    def seed_settings(self) -> None:
        data = self.load("site.yaml").get("site_settings", {})
        row = SiteSettings.load()
        changed = [self.fill(row, name, value) for name, value in data.items()]
        if any(changed):
            row.save()
            self.stdout.write("site settings: updated")
        self.seed_site_host()

    def seed_site_text(self) -> None:
        """The core's SiteText row of each language (T70: the request form's privacy
        line); blank fields are filled, an editor's text stays."""
        for code, values in (self.load("site.yaml").get("site_text") or {}).items():
            locale = Locale.objects.filter(language_code=code).first()
            if locale is None:
                continue
            row = SiteText.objects.filter(locale=locale).first()
            if row is None:  # a translation of the default language's row, if there is one
                source = SiteText.objects.filter(locale=Locale.get_default()).first()
                row = source.copy_for_translation(locale) if source else SiteText(locale=locale)
                for name, value in values.items():
                    setattr(row, name, value)
                row.save()
                self.changes += 1
                continue
            changed = [self.fill(row, name, value) for name, value in values.items()]
            if any(changed):
                row.save()

    def seed_site_host(self) -> None:
        """The default Wagtail site takes the host of ``WAGTAILADMIN_BASE_URL`` while it
        still says "localhost" (D55): links in mail, the sitemap and canonical URLs are
        built from it. A host an editor set is kept."""
        from urllib.parse import urlsplit

        from wagtail.models import Site

        base = urlsplit(settings.WAGTAILADMIN_BASE_URL)
        site = Site.objects.filter(is_default_site=True).first()
        if site is None or site.hostname != "localhost" or base.hostname in (None, "localhost"):
            return
        site.hostname = base.hostname
        site.port = base.port or (443 if base.scheme == "https" else 80)
        site.save()
        self.changes += 1
        self.stdout.write(f"site: {site.hostname}:{site.port}")

    # -- pages ----------------------------------------------------------------------

    def seed_language(self, code: str) -> None:
        data = self.load(f"{code}.yaml")
        locale = Locale.objects.get(language_code=code)
        if "offices" in data:  # first: programs and routing rules point to office pages
            self.seed_offices(locale, data["offices"])
        if "services" in data:
            self.seed_services(locale, data["services"], data.get("psi") or {})
        if "industries" in data:
            self.seed_industries(locale, data["industries"])
        if "programs" in data:
            self.seed_programs(locale, data["programs"])
        if "sustainability" in data:  # after the programs: next to them in the menu (T63)
            self.seed_sustainability(locale, data["sustainability"])
        if "news" in data:  # after the programs: an update names its program
            self.seed_news(locale, data["news"])
        if "verify" in data:
            self.seed_verify(locale, data["verify"])
        if "about" in data:  # after the offices: people work from an office page
            self.seed_about(locale, data["about"], data.get("trust") or {})
        if "complaints" in data or "careers" in data:  # under About (T23)
            self.seed_form_pages(locale, data)
        if "training" in data:
            self.seed_training(locale, data["training"])
        if "resources" in data:  # after the policies (T22): downloads point to their PDFs
            self.seed_resources(locale, data["resources"])
        if "contact" in data:  # last in the menu (design header)
            self.seed_contact(locale, data["contact"])
        if "client_area" in data:  # T53: links to the hubs and the offices above
            self.seed_client_area(locale, data["client_area"])
        if "home" in data:  # last: its cards and rows link to the hub pages above (T9)
            self.seed_home(locale, data["home"])

    def seed_home(self, locale: Locale, data: dict) -> None:
        home = HomePage.objects.filter(locale=locale).first()
        if home is None:
            self.stdout.write(f"{locale.language_code}: no home page (run zeneon_setup_locales)")
            return
        changed = [self.fill(home, name, data.get(name)) for name in ("title", *HOME_FIELDS)]
        sections = data.get("sections")
        if sections and (self.reset or not home.sections.raw_data):
            home.sections = self.link_pages(home, sections)
            self.changes += 1
            changed.append(True)
        elif sections:
            changed.append(self.fill_tile_countries(home, sections))
        if any(changed):
            home.draft_title = home.title
            revision = home.save_revision()
            revision.publish()
            self.stdout.write(f"{locale.language_code}: home page updated")

    def fill_tile_countries(self, home, sections) -> bool:
        """Fill a blank caption (the country of a tile, T40) on the home program cards
        whose title is still the seeded title. An editor's caption or title is kept."""
        seeded = {}
        for section in sections:
            if section.get("type") == "programs":
                value = section.get("value", {})
                for card in [value.get("featured", {}), *value.get("cards", [])]:
                    if card.get("caption"):
                        seeded[card.get("title")] = card["caption"]
        raw = [dict(block) for block in home.sections.raw_data]
        filled = False
        for block in raw:
            if block.get("type") != "programs":
                continue
            value = block["value"] = dict(block["value"])
            cards = [value.get("featured") or {}]
            cards += [item.get("value", item) for item in value.get("cards") or []]
            for card in cards:
                caption = seeded.get(card.get("title"))
                if caption and not card.get("caption"):
                    card["caption"] = caption
                    filled = True
        if filled:
            home.sections = raw
            self.changes += 1
        return filled

    PAGE_KEYS = ("page", "link_page")

    def link_pages(self, home, value):
        """Swap each ``page``/``link_page`` path (``services/inspection``) for the live
        page's id under this home; a path with no live page yet is dropped (D29)."""
        if isinstance(value, list):
            return [self.link_pages(home, item) for item in value]
        if not isinstance(value, dict):
            return value
        out = {}
        for key, item in value.items():
            if key in self.PAGE_KEYS and isinstance(item, str):
                url_path = f"{home.url_path}{item.strip('/')}/"
                page = Page.objects.live().filter(url_path=url_path).first()
                if page is None:
                    self.stderr.write(f"home link: no live page {item}")
                    continue
                out[key] = page.pk
            else:
                out[key] = self.link_pages(home, item)
        return out

    TEXT_FIELDS = (models.CharField, models.TextField)

    def seed_replaced(self) -> None:
        """``seed/replaced.yaml``: a text an earlier seed wrote, and the text that takes
        its place (T43, D82: the current site's own words in place of a design text).
        The seed fills blanks only, so a changed seed text does not reach a page that
        has the earlier one. Here a field that still holds exactly the earlier text gets
        the new one; a text an editor changed is never equal to it and stays."""
        rows = self.load("replaced.yaml").get("replaced") or []
        texts = {row["was"]: row["now"] for row in rows}
        if not texts:
            return
        pages = Page.objects.filter(depth__gte=2, locale=Locale.get_default()).order_by("path")
        for page in pages.specific():
            if not self.may_fill(page):
                continue
            changed = False
            for field in page._meta.get_fields():
                if isinstance(field, self.TEXT_FIELDS) and getattr(page, field.name) in texts:
                    setattr(page, field.name, texts[getattr(page, field.name)])
                    changed = True
            if changed:
                revision = page.save_revision()
                if page.live:
                    revision.publish()
                self.changes += 1

    PLACEHOLDER = re.compile(r"\[[^\[\]]+\]")

    @classmethod
    def holes(cls, value) -> int:
        """The number of bracketed placeholders in the texts of a part's value. Only
        the texts count: the lists and row ids of the stored form have brackets too."""
        if isinstance(value, str):
            return len(cls.PLACEHOLDER.findall(value))
        if isinstance(value, dict):
            return sum(cls.holes(item) for key, item in value.items() if key != "id")
        if isinstance(value, list):
            return sum(cls.holes(item) for item in value)
        return 0

    def refresh_parts(self, page, seeded: list) -> bool:
        """A part that still shows a bracketed placeholder takes the seed's part of the
        same type when the seed now has fewer placeholders in it (T43: the current site
        gave the fact). A part with no placeholder left is an editor's finished part and
        is never touched."""
        by_type = {part["type"]: part.get("value") for part in seeded}
        stored = [dict(block) for block in page.parts.raw_data]
        changed = False
        for block in stored:
            new = by_type.get(block["type"])
            if new is None:
                continue
            old_holes, new_holes = self.holes(block.get("value")), self.holes(new)
            if old_holes and new_holes < old_holes:
                block["value"] = new
                changed = True
        if changed:
            page.parts = stored
            page.save_revision().publish()
            self.changes += 1
        return changed

    def seed_editor_form(self) -> None:
        """Every StreamField of every page of the default language in the form the page
        editor stores (``apps.pages.streams``, D81): only then can the page be
        translated. The content stays as it is. A page with an editor's draft, and a
        page that is not live, keeps its latest revision: only its stored row changes."""
        pages = Page.objects.filter(depth__gte=2, locale=Locale.get_default()).order_by("path")
        for page in pages.specific():
            names = put_in_editor_form(page)
            if not names:
                continue
            if page.live and not page.has_unpublished_changes:
                page.save_revision().publish()
            else:
                page.save(update_fields=names, clean=False)
            self.changes += 1

    # -- other languages (T29, D81) ---------------------------------------------------

    def seed_translation(self, code: str) -> None:
        """The pages named in ``seed/<code>.yaml`` as translations of the default-
        language pages, with the file's text (``seed_page_translation`` of the core:
        each text is a string translation, so a translator sees it in the admin and in
        the review sheet). A text that has a translation already is kept, so a
        translator's work is safe. A live page gets a live translation; a draft stays a
        draft. The texts are drafts until the reviewer approves them (P-5)."""
        locale = Locale.objects.get(language_code=code)
        strings = translated.strings(code)
        same = translated.same(code)
        for path, page in translated.pages(code):
            result = seed_page_translation(page, locale, strings, publish=page.live)
            self.changes += result.added
            left = [
                text
                for text in result.missing
                if text not in same and any(letter.isalpha() for letter in text)
            ]
            if left:  # `manage.py arabic_pages` lists them
                self.stderr.write(f"{code}: {path or 'home'}: {len(left)} text(s) not translated")
        self.stdout.write(f"{code}: translated pages checked")

    def seed_schema_translations(self, schemas: dict, programs: dict) -> None:
        """The request questions of each translated page in its language: the same keys,
        the labels from ``seed/<code>.yaml`` (a label with no translation stays as it
        is). Made once; an editor's questions are kept unless ``--reset``."""
        default = Locale.get_default()
        for code in getattr(self, "translated", []):
            locale = Locale.objects.get(language_code=code)
            strings = translated.strings(code)
            for _path, topic in translated.pages(code):
                source = RequestSchema.objects.filter(topic=topic, locale=default).first()
                if source is None:
                    continue
                rows = list(schemas.get(self.schema_key(topic), []))
                if isinstance(topic, ProgramPage):
                    rows += programs.get(topic.slug, [])
                questions = json.dumps(
                    [self.question(self.translated_row(row, strings)) for row in rows]
                )
                schema = RequestSchema.objects.filter(topic=topic, locale=locale).first()
                if schema is None:
                    RequestSchema.objects.create(
                        topic=topic,
                        locale=locale,
                        translation_key=source.translation_key,
                        questions=questions,
                    )
                    self.changes += 1
                elif self.reset:
                    schema.questions = questions
                    schema.save()
                    self.changes += 1

    @classmethod
    def translated_row(cls, row, strings: dict):
        """A question row with its labels and help texts translated."""
        if isinstance(row, list):
            return [cls.translated_row(item, strings) for item in row]
        if not isinstance(row, dict):
            return row
        return {
            name: strings.get(value, value)
            if name in ("label", "help") and isinstance(value, str)
            else cls.translated_row(value, strings)
            for name, value in row.items()
        }

    # -- services (T10) -------------------------------------------------------------

    def child(self, parent, model, slug: str, title: str, *, live: bool, **fields):
        """The child page ``slug`` of ``parent``, created when missing. Returns
        ``(page, touchable)``: False when an editor has unpublished changes on it, so the
        seed leaves it alone. A draft the seed created is never touched again."""
        page = parent.get_children().filter(slug=slug).specific().first()
        if page is not None:
            return page, not page.has_unpublished_changes
        page = model(title=title, slug=slug, live=live, **fields)
        parent.add_child(instance=page)
        revision = page.save_revision()
        if live:
            revision.publish()
        self.changes += 1
        return model.objects.get(pk=page.pk), live

    @staticmethod
    def seed_made(page) -> bool:
        """True for a page no person has saved: every revision is the seed's own."""
        return not page.revisions.exclude(user=None).exists()

    def may_fill(self, page) -> bool:
        """The seed may fill a live page with no draft, and a draft the seed made itself
        (T43: the drafts of T10 and T23 get the current site's text and go live)."""
        if page.live:
            return not page.has_unpublished_changes
        return self.seed_made(page)

    def fill_and_publish(self, page, data: dict, names, streams=()) -> bool:
        """``fill_page`` for a page that may still be a seed draft: it is published when
        something was filled, or when it is a draft and now has its text."""
        was_live = page.live
        changed = [self.fill(page, name, data.get(name)) for name in names]
        for name, value in streams:
            if value and (self.reset or not getattr(page, name).raw_data):
                setattr(page, name, value)
                self.changes += 1
                changed.append(True)
        if any(changed) or not was_live:
            page.save_revision().publish()
            if not was_live and not any(changed):
                self.changes += 1
        return any(changed)

    def fill_page(self, page, data: dict, names, streams=()) -> bool:
        changed = [self.fill(page, name, data.get(name)) for name in names]
        for name, value in streams:
            if value and (self.reset or not getattr(page, name).raw_data):
                setattr(page, name, value)
                self.changes += 1
                changed.append(True)
        if any(changed):
            page.save_revision().publish()
        return any(changed)

    def seed_services(self, locale: Locale, data: dict, psi: dict) -> None:
        home = HomePage.objects.filter(locale=locale).first()
        if home is None:
            return
        index, touch = self.child(
            home,
            ServiceIndexPage,
            data["slug"],
            data["title"],
            live=True,
            show_in_menus=True,
            intro=data.get("intro", ""),
            header_caption=data.get("header_caption", ""),
        )
        if touch:
            self.fill_page(index, data, ("intro", "header_caption"))
        psi_page = None
        moved_file = self.load("service-pages.yaml")  # the current site's text (T43, D82)
        moved_groups = moved_file.get("groups") or {}
        for g in data.get("groups", []):
            g = {**moved_groups.get(g["slug"], {}), **g}  # en.yaml wins where it has a text
            group, touch = self.child(
                index,
                ServiceGroupPage,
                g["slug"],
                g["title"],
                live=True,
                group=g["group"],
            )
            if touch:
                points = [{"type": "point", "value": text} for text in g.get("how_points", [])]
                self.fill_page(
                    group,
                    g,
                    ("summary", "intro", "header_caption", "link_label", "how_heading"),
                    streams=[("how_points", points)],
                )
            for s in g.get("services", []):
                is_psi = s.get("page") == "psi"
                fields = {k: s[k] for k in ("summary", "card_caption") if k in s}
                page, _touch = self.child(
                    group, ServicePage, s["slug"], s["title"], live=is_psi, **fields
                )
                if is_psi:
                    psi_page = page
        if psi_page is not None and psi:
            self.seed_psi(home, psi_page.specific, psi)
        moved = moved_file.get("service_pages") or {}
        titles = {
            s["slug"]: s["title"] for g in data.get("groups", []) for s in g.get("services", [])
        }
        for slug, item in moved.items():
            page = ServicePage.objects.descendant_of(index).filter(slug=slug).first()
            if page is None:
                self.stderr.write(f"service page: no page {slug}")
            elif item.get("brochure") and (
                emptied := self.rewrite_seed_page(page, item, titles.get(slug))
            ):
                self.seed_service_page(home, emptied, item)
            elif self.may_fill(page):
                self.seed_service_page(home, page, item)
            self.fill_contact_person(page, item)
            self.fill_standard_documents(page, item)
        for slug in moved_file.get("retired") or []:
            # T64: a page the seed made that the new content has no place for goes
            # offline (its address redirects); a page a person saved stays.
            page = ServicePage.objects.descendant_of(index).filter(slug=slug, live=True).first()
            if page is not None and self.seed_made(page) and not page.has_unpublished_changes:
                page.unpublish()
                self.changes += 1
        self.stdout.write(f"{locale.language_code}: services checked")

    SERVICE_PAGE_FIELDS = ("summary", "card_caption", "intro", "header_caption", "talk_label")

    def rewrite_seed_page(self, page, item: dict, title: str | None):
        """T63 (D107): a page the seed made with an older text (T43), or a new seed draft,
        takes the brochure text: its fields (the default button label too) and parts are
        emptied, then filled as a new page. Only while no
        person has saved it and its intro is not yet the brochure's, so a second run and
        an editor's text are left alone. The emptied page, or None."""
        if not self.seed_made(page) or not self.may_fill(page):
            return None
        if page.intro == item.get("intro"):
            return None
        if title:
            page.title = title
        for name in self.SERVICE_PAGE_FIELDS:
            setattr(page, name, "")
        page.parts = []
        page.save_revision()
        self.changes += 1
        return page

    def fill_contact_person(self, page, item: dict) -> None:
        """T67: a contact part with no person gets the seed's person (found or made by
        title), on a page no person has saved; an editor's choice stays."""
        if page is None or not self.seed_made(page) or not self.may_fill(page):
            return
        row = next(
            (p["value"].get("person") for p in item.get("parts", []) if p["type"] == "contact"),
            None,
        )
        if not isinstance(row, dict):
            return
        page = ServicePage.objects.get(pk=page.pk)
        parts = list(page.parts.raw_data)
        for index, block in enumerate(parts):
            value = dict(block.get("value") or {})
            if block.get("type") == "contact" and not value.get("person"):
                value["person"] = self.person(page.locale, row).pk
                parts[index] = {**block, "value": value}
                page.parts = parts
                revision = page.save_revision()
                if page.live:
                    revision.publish()
                self.changes += 1
                return

    def standard_row(self, row: dict) -> dict:
        """A Standards row with its ``document`` (a seed PDF) as the document's id (T69)."""
        row = dict(row)
        if isinstance(row.get("document"), dict):
            row["document"] = self.document(row["document"]).pk
        return row

    def fill_standard_documents(self, page, item: dict) -> None:
        """T69 (D115): a Standards row with no PDF gets the seed's PDF (matched by its
        number), on a page no person has saved; an editor's choice stays."""
        if page is None or not self.seed_made(page) or not self.may_fill(page):
            return
        files = {
            row.get("number"): row["document"]
            for part in item.get("parts", [])
            if part["type"] == "standards"
            for row in (part.get("value") or {}).get("standards") or []
            if isinstance(row.get("document"), dict)
        }
        if not files:
            return
        page = ServicePage.objects.get(pk=page.pk)
        parts = list(page.parts.raw_data)
        changed = False
        for index, block in enumerate(parts):
            if block.get("type") != "standards":
                continue
            value = dict(block.get("value") or {})
            rows = []
            for entry in value.get("standards") or []:
                wrapped = entry.get("type") == "item" and "value" in entry  # ListBlock item
                row = dict(entry["value"] if wrapped else entry)
                if not row.get("document") and row.get("number") in files:
                    row["document"] = self.document(files[row["number"]]).pk
                    changed = True
                rows.append({**entry, "value": row} if wrapped else row)
            value["standards"] = rows
            parts[index] = {**block, "value": value}
        if changed:
            page.parts = parts
            revision = page.save_revision()
            if page.live:
                revision.publish()
            self.changes += 1

    def seed_service_page(self, home, page, data: dict) -> None:
        """A service page with the current site's text (T43, D82): its parts hold what
        ticqc.ae says; a part the current site has no text for is empty and not drawn.
        The page goes live; an editor may publish it with its empty parts (D84)."""
        parts = []
        for part in data.get("parts", []):
            value = dict(part.get("value") or {})
            if part["type"] == "related":
                found = home.get_descendants().filter(slug__in=value.get("pages") or [])
                by_slug = {p.slug: p.pk for p in found}
                value["pages"] = [by_slug[s] for s in value.get("pages") or [] if s in by_slug]
            if part["type"] == "contact" and isinstance(value.get("person"), dict):
                # The named contact (T51): a Person found or made by title.
                value["person"] = self.person(page.locale, value["person"]).pk
            if part["type"] == "standards":
                rows = value.get("standards") or []
                value["standards"] = [self.standard_row(row) for row in rows]
            parts.append({"type": part["type"], "value": value})
        self.fill_and_publish(page, data, self.SERVICE_PAGE_FIELDS, streams=[("parts", parts)])

    def seed_psi(self, home, page, data: dict) -> None:
        if page.has_unpublished_changes:
            return
        parts = []
        for part in data.get("parts", []):
            value = dict(part["value"])
            if part["type"] == "related":
                pages = home.get_descendants().filter(slug__in=value["pages"])
                by_slug = {p.slug: p.pk for p in pages}
                value["pages"] = [by_slug[s] for s in value["pages"] if s in by_slug]
            parts.append({"type": part["type"], "value": value})
        self.fill_page(
            page,
            data,
            ("intro", "header_caption", "talk_label", *SERVICE_FACT_FIELDS),
            streams=[("parts", parts)],
        )

    # -- industries (T11) -----------------------------------------------------------

    INDUSTRY_FIELDS = (
        "summary",
        "card_caption",
        "intro",
        "header_caption",
        "services_heading",
        "why_heading",
        "why_text",
        "fact_contact",
        "fact_contact_note",
    )

    def seed_industries(self, locale: Locale, data: dict) -> None:
        home = HomePage.objects.filter(locale=locale).first()
        if home is None:
            return
        index, touch = self.child(
            home,
            IndustryIndexPage,
            data["slug"],
            data["title"],
            live=True,
            show_in_menus=True,
        )
        if touch:
            self.fill_page(index, data, ("intro", "header_caption", "heading"))
        service_root = ServiceIndexPage.objects.filter(locale=locale).first()
        moved = self.load("industry-pages.yaml").get("industry_pages") or {}
        for item in data.get("pages", []):
            # The current site's text for this sector (T43, D82); en.yaml wins.
            item = {**moved.get(item["slug"], {}), **item}
            page, touch = self.child(index, IndustryPage, item["slug"], item["title"], live=True)
            if not touch:
                continue
            cards = [
                {"type": "card", "value": value}
                for value in (self.service_card(service_root, c) for c in item.get("services", []))
                if value
            ]
            figures = [{"type": "figure", "value": f} for f in item.get("figures", [])]
            points = [{"type": "point", "value": text} for text in item.get("where_points", [])]
            self.fill_page(
                page,
                item,
                self.INDUSTRY_FIELDS,
                streams=[("services", cards), ("figures", figures), ("where_points", points)],
            )
        self.stdout.write(f"{locale.language_code}: industries checked")

    def service_card(self, service_root, card: dict):
        """A service card value, its page found by slug under the services hub."""
        if service_root is None:
            return None
        page = (
            service_root.get_descendants(inclusive=True)
            .type(ServicePage, ServiceGroupPage)
            .filter(slug=card["page"])
            .first()
        )
        if page is None:
            self.stderr.write(f"industry card: no service page {card['page']}")
            return None
        return {"page": page.pk, "title": card.get("title", ""), "text": card["text"]}

    # -- programs and news (T18, D44) -------------------------------------------------

    PROGRAM_INDEX_FIELDS = (
        "menu_title",
        "intro",
        "header_caption",
        "heading",
        "rule_line",
        "updates_heading",
        "updates_text",
        "ask_heading",
        "ask_text",
    )
    PROGRAM_FIELDS = (
        "intro",
        "header_caption",
        "country",
        "summary",
        "regulator_name",
        "regulator_abbreviation",
        "regulator_url",
        "appointment_status",
        "appointment_date",
        "appointment_reference",
        "owning_office_name",
        "request_label",
        "talk_label",
        "fact_appointed_note",
        "fact_status_note",
    )

    @staticmethod
    def dates(data: dict, *names) -> dict:
        """``data`` with each of ``names`` as a date (YAML may give a string)."""
        out = dict(data)
        for name in names:
            if isinstance(out.get(name), str):
                out[name] = datetime.date.fromisoformat(out[name])
        return out

    def seed_programs(self, locale: Locale, data: dict) -> None:
        home = HomePage.objects.filter(locale=locale).first()
        if home is None:
            return
        index, touch = self.child(
            home, ProgramIndexPage, data["slug"], data["title"], live=True, show_in_menus=True
        )
        if touch:
            pending = [{"type": "pending", "value": card} for card in data.get("pending", [])]
            self.fill_page(index, data, self.PROGRAM_INDEX_FIELDS, streams=[("pending", pending)])
        feed = data.get("updates_page")
        if feed:
            page, touch = self.child(
                index, RegulatoryUpdatesPage, feed["slug"], feed["title"], live=True
            )
            if touch:
                self.fill_page(page, feed, ("intro",))
        # After the pages of en.yaml: the programs with the current site's text (T43, D82).
        moved = self.load("program-pages.yaml").get("program_pages") or []
        for item in [*data.get("pages", []), *moved]:
            page, touch = self.child(index, ProgramPage, item["slug"], item["title"], live=True)
            office = OfficePage.objects.filter(
                locale=locale, slug=item.get("owning_office") or "-"
            ).first()
            if touch and office is not None and page.owning_office_id is None:
                page.owning_office = office
                page.save_revision().publish()
                self.changes += 1
            if touch:
                self.fill_page(
                    page,
                    self.dates(item, "appointment_date"),
                    self.PROGRAM_FIELDS,
                    streams=[("parts", item.get("parts", []))],
                )
                self.refresh_parts(page, item.get("parts", []))
        # The services hub's Programs card goes to this section (ServiceGroupPage.see_also).
        group = ServiceGroupPage.objects.filter(locale=locale, group="programs").first()
        if group is not None and group.see_also_id is None and not group.has_unpublished_changes:
            group.see_also = index
            group.save_revision().publish()
            self.changes += 1
        self.stdout.write(f"{locale.language_code}: programs checked")

    SUSTAINABILITY_FIELDS = ("intro", "header_caption", "separation_note", "why_heading")

    def seed_sustainability(self, locale: Locale, data: dict) -> None:
        """The Sustainability hub under Home, in the menu after CoC Programs (T63, D107):
        a tile for each service page of the brochures (page found by slug, an icon), the
        separation note and "why us". The services hub's Sustainability card goes here."""
        home = HomePage.objects.filter(locale=locale).first()
        services = ServiceIndexPage.objects.filter(locale=locale).first()
        if home is None or services is None:
            return
        hub, touch = self.child(
            home, SustainabilityPage, data["slug"], data["title"], live=True, show_in_menus=True
        )
        if touch and self.seed_made(hub) and hub.sections.raw_data and hub.intro != data["intro"]:
            # T64: a hub with only an older seed text (T63) takes the new one; a hub a
            # person saved keeps its text.
            for name in ("intro", "separation_note", "why_heading"):
                setattr(hub, name, "")
            hub.sections = []
            hub.why_points = []
            hub.save_revision()
            self.changes += 1
        if touch:
            found = services.get_descendants().type(ServicePage)
            by_slug = {p.slug: p.pk for p in found}
            sections = [
                {
                    "type": "section",
                    "value": {
                        "heading": section["heading"],
                        "text": section.get("text", ""),
                        "tiles": [
                            {"page": by_slug[tile["page"]], "icon": tile["icon"]}
                            for tile in section.get("tiles", [])
                            if tile["page"] in by_slug
                        ],
                    },
                }
                for section in data.get("sections", [])
            ]
            points = [{"type": "point", "value": row} for row in data.get("why_points", [])]
            self.fill_page(
                hub,
                data,
                self.SUSTAINABILITY_FIELDS,
                streams=[("sections", sections), ("why_points", points)],
            )
        programs = ProgramIndexPage.objects.filter(locale=locale).first()
        hub = SustainabilityPage.objects.get(pk=hub.pk)
        if programs is not None:
            before = hub.get_prev_siblings().first()
            if before is None or before.pk != programs.pk:
                hub.move(programs, pos="right")
                self.changes += 1
        group = ServiceGroupPage.objects.filter(locale=locale, group="sustainability").first()
        if group is not None and group.see_also_id is None and not group.has_unpublished_changes:
            group.see_also = hub
            group.save_revision().publish()
            self.changes += 1
        self.stdout.write(f"{locale.language_code}: sustainability checked")

    def seed_news(self, locale: Locale, data: dict) -> None:
        home = HomePage.objects.filter(locale=locale).first()
        if home is None:
            return
        index, touch = self.child(home, NewsIndexPage, data["slug"], data["title"], live=True)
        if touch:
            self.fill_page(index, data, ("intro",))
        programs = {p.slug: p for p in ProgramPage.objects.filter(locale=locale)}
        for item in data.get("pages", []):
            item = self.dates(item, "date")
            page, touch = self.child(
                index,
                NewsPage,
                item["slug"],
                item["title"],
                live=True,
                kind=item.get("kind", "news"),
                date=item["date"],
                program=programs.get(item.get("program")),
            )
            if touch:
                self.fill_page(page, item, ("standfirst", "body", "office_name"))
        self.stdout.write(f"{locale.language_code}: news checked")

    VERIFY_FIELDS = (
        "intro",
        "input_label",
        "button_label",
        "shown_note",
        "fraud_warning",
        "head_office_contact",
        "mismatch_heading",
        "mismatch_text",
        "answers_heading",
        "answers",
        "answers_note",
    )

    def seed_verify(self, locale: Locale, data: dict) -> None:
        """The Verify page's text (T19). Certificates are never seeded: they come from
        ``import_certificates`` (seed/certificates-sample.csv is for staging only)."""
        home = HomePage.objects.filter(locale=locale).first()
        if home is None:
            return
        page, touch = self.child(home, VerifyPage, data["slug"], data["title"], live=True)
        if touch:
            self.fill_page(page, data, self.VERIFY_FIELDS)
        self.stdout.write(f"{locale.language_code}: verify checked")

    def seed_offices(self, locale: Locale, data: dict) -> None:
        """The office index and one page per row of seed/offices.yaml (T20), each with
        its editor group and collection (``add_office``). Default language only: other
        languages are translations an office makes (T29)."""
        home = HomePage.objects.filter(locale=locale).first()
        if home is None or locale != Locale.get_default():
            return
        index, touch = self.child(home, OfficeIndexPage, data["slug"], data["title"], live=True)
        if touch:
            self.fill_page(index, data, ("intro",))
        for slug, row in office_rows().items():
            page = OfficePage.objects.child_of(index).filter(slug=slug).specific().first()
            if page is None:
                page = create_office(index, row)
                self.changes += 1
            elif not page.has_unpublished_changes and fill_office(page, row):
                self.changes += 1
            self.changes += min(setup_office(page)[2], 1)
        self.stdout.write(f"{locale.language_code}: offices checked")

    # -- About, Leadership, Our group (T21) ------------------------------------------

    ABOUT_FIELDS = ("seo_title", "intro", "header_caption", "fact_founded", "fact_founded_note")
    LEADERSHIP_FIELDS = ("intro", "ceo_quote", "note")
    GROUP_FIELDS = ("intro", "independence_heading", "independence", "independence_link_label")

    def seed_about(self, locale: Locale, data: dict, trust: dict) -> None:
        """About and its two children; the people of the Leadership page as ``Person``
        snippets with "[Name]" and not agreed to be named (P-16). The section links are
        set after the children exist (a path with no page keeps the card unlinked)."""
        home = HomePage.objects.filter(locale=locale).first()
        if home is None:
            return
        about, touch_about = self.child(
            home, AboutPage, data["slug"], data["title"], live=True, show_in_menus=True
        )
        people = {key: self.person(locale, row) for key, row in (data.get("people") or {}).items()}

        lead = data.get("leadership")
        if lead:
            page, touch = self.child(
                about, LeadershipPage, lead["slug"], lead["title"], live=True, show_in_menus=True
            )
            if touch:
                ceo = people.get(lead.get("ceo"))
                new_ceo = page.ceo_id is None and ceo is not None
                if new_ceo:
                    page.ceo = ceo
                    self.changes += 1
                groups = [
                    {
                        "type": "group",
                        "value": {
                            "heading": group["heading"],
                            "style": group.get("style", "large"),
                            "people": [people[key].pk for key in group["people"] if key in people],
                        },
                    }
                    for group in lead.get("groups", [])
                ]
                published = self.fill_page(
                    page, lead, self.LEADERSHIP_FIELDS, streams=[("groups", groups)]
                )
                if new_ceo and not published:
                    page.save_revision().publish()

        grp = data.get("group")
        if grp:
            page, touch = self.child(
                about,
                GroupPage,
                grp["slug"],
                grp["title"],
                live=True,
                show_in_menus=True,
                independence=grp["independence"],
            )
            if touch:
                companies = [
                    {"type": "company", "value": self.company_row(row)}
                    for row in grp.get("companies", [])
                ]
                self.fill_page(page, grp, self.GROUP_FIELDS, streams=[("companies", companies)])

        if trust:  # before the sections: their cards link to the trust pages (T22)
            self.seed_trust(locale, home, about, trust)

        if touch_about:
            sections = data.get("sections")
            if sections and (self.reset or not about.sections.raw_data):
                sections = self.link_pages(home, sections)
            self.fill_page(about, data, self.ABOUT_FIELDS, streams=[("sections", sections)])
            self.seed_statements(about, data.get("sections") or [])
            self.seed_about_links(home, about, data.get("sections") or [])
        self.stdout.write(f"{locale.language_code}: about checked")

    NEW_ABOUT_LINKS = ("about/policies-and-procedures",)  # T69 (D115)

    def seed_about_links(self, home, about, sections) -> None:
        """T69 (D115): a link added to the seed after About was filled goes into the
        story links and the "In this section" links, after the link before it in the
        seed, once. A page a person has saved is left alone."""
        if not self.seed_made(about) or about.has_unpublished_changes:
            return

        def page_of(entry):
            return (entry["value"] if entry.get("type") == "item" else entry).get("page")

        raw = list(about.sections.raw_data)
        changed = False
        for n, block in enumerate(raw):
            new = next((s for s in sections if s["type"] == block["type"]), None)
            value = dict(block.get("value") or {})
            if new is None or "links" not in value:
                continue
            seed_links = new["value"].get("links") or []
            links = list(value["links"] or [])
            for k, link in enumerate(seed_links):
                if link.get("page") not in self.NEW_ABOUT_LINKS:
                    continue
                row = self.link_pages(home, link)
                if "page" not in row or row["page"] in [page_of(e) for e in links]:
                    continue
                before = self.link_pages(home, seed_links[k - 1]).get("page") if k else None
                at = next(
                    (i + 1 for i, e in enumerate(links) if before and page_of(e) == before),
                    len(links),
                )
                wrapped = bool(links) and links[0].get("type") == "item"
                entry = {"type": "item", "value": row, "id": str(uuid.uuid4())}
                links.insert(at, entry if wrapped else row)
                changed = True
            value["links"] = links
            raw[n] = {**block, "value": value}
        if changed:
            about.sections = raw
            about.save_revision().publish()
            self.changes += 1

    def seed_statements(self, about, sections) -> None:
        """Mission, vision and values (T43, D85) on an About page the seed filled before
        they were in the seed: the section goes in after the story, once. A page a person
        has saved is left alone; the editor adds the section in the admin."""
        new = next((s for s in sections if s["type"] == "statements"), None)
        raw = list(about.sections.raw_data)
        if new is None or not self.seed_made(about):
            return
        if any(block["type"] == "statements" for block in raw):
            return
        at = next((n + 1 for n, b in enumerate(raw) if b["type"] == "story"), 0)
        raw.insert(at, {"type": "statements", "value": new["value"]})
        about.sections = raw
        about.save_revision().publish()
        self.changes += 1

    # -- Accreditations and policy pages (T22) ----------------------------------------

    ACCREDITATIONS_FIELDS = ("intro",)  # T46, D89: no table, rules or marks list
    POLICY_FIELDS = ("intro", "document_code", "version", "issuing_entity", "other_pdf_label")

    def seed_trust(self, locale: Locale, home, about, data: dict) -> None:
        """The Accreditation rows (default language: the snippet is not translated), the
        Accreditations page and the policy pages. A policy page is live only with its
        four document facts (code, issue, date, owner); else it stays a draft."""
        owner = Person.objects.filter(locale=locale, title=data.get("owner", "")).first()
        if locale == Locale.get_default():
            for order, row in enumerate(data.get("accreditations", [])):
                self.accreditation(order, row)

        page_data = data.get("accreditations_page")
        if page_data:
            page, touch = self.child(
                about,
                AccreditationsPage,
                page_data["slug"],
                page_data["title"],
                live=True,
                show_in_menus=True,
            )
            if touch:
                self.fill_page(page, page_data, self.ACCREDITATIONS_FIELDS)

        for item in data.get("policies", []):
            self.policy(home, about, item, owner)

        page_data = data.get("policies_page")  # T69 (D115): not in the menus (D113)
        if page_data:
            page, touch = self.child(
                about, PoliciesPage, page_data["slug"], page_data["title"], live=True
            )
            if touch:
                self.fill_page(page, page_data, ("intro",))
        self.stdout.write(f"{locale.language_code}: trust pages checked")

    def policy(self, home, about, item: dict, owner) -> None:
        date = item.get("effective_date")
        facts = {
            **{name: item.get(name, "") for name in self.POLICY_FIELDS},
            "effective_date": datetime.date.fromisoformat(date) if date else None,
            "document_owner": owner if date else None,
            "pdf": self.document(item["pdf"]) if item.get("pdf") else None,
            "other_pdf": self.document(item["other_pdf"]) if item.get("other_pdf") else None,
            "sections": [{"type": "section", "value": row} for row in item.get("sections", [])],
            "related": [
                {"type": "page", "value": row["page"]}
                for row in self.link_pages(home, [{"page": p} for p in item.get("related", [])])
                if "page" in row
            ],
        }
        live = all(facts.get(name) for name in CONTENT_PAGE_REQUIRED)
        page = about.get_children().filter(slug=item["slug"]).specific().first()
        if page is None:  # made once, live or as a draft with all its text
            page = ContentPage(
                title=item["title"], slug=item["slug"], live=live, show_in_menus=True, **facts
            )
            about.add_child(instance=page)
            revision = page.save_revision()
            if live:
                revision.publish()
            self.changes += 1
            return
        if page.has_unpublished_changes or not page.live:
            return  # an editor's draft, or a seed draft waiting for its facts
        changed = [
            self.fill(page, name, facts[name])
            for name in (
                *self.POLICY_FIELDS,
                "effective_date",
                "document_owner",
                "pdf",
                "other_pdf",
            )
        ]
        for name in ("sections", "related"):
            if facts[name] and (self.reset or not getattr(page, name).raw_data):
                setattr(page, name, facts[name])
                self.changes += 1
                changed.append(True)
        if any(changed):
            page.save_revision().publish()

    def accreditation(self, order: int, row: dict) -> None:
        """One public row, matched by body and scheme; blank fields are filled. A
        ``symbol`` is a file in ``seed/marks/`` (the body's own symbol as TIC showed it on
        ticqc.ae, D32; T44, D87); a ``certificate`` is a PDF in ``seed/documents/``, the
        copy TIC holds (T46, D89)."""
        symbol = row.pop("symbol", None)
        certificate = row.pop("certificate", None)
        if certificate:
            row["certificate_file"] = self.document(certificate)
        row = {
            **row,
            "valid_until": datetime.date.fromisoformat(row["valid_until"])
            if row.get("valid_until")
            else None,
            "symbol_image": self.mark_image(symbol) if symbol else None,
        }
        item = Accreditation.objects.filter(
            body=row["body"], standard_or_scheme=row["standard_or_scheme"]
        ).first()
        if item is None:
            item = Accreditation(sort_order=order, is_public=True, **row)
            item.full_clean()
            item.save()
            self.changes += 1
            return
        changed = [self.fill(item, name, value) for name, value in row.items()]
        if any(changed):
            item.full_clean()
            item.save()

    def company_row(self, row: dict) -> dict:
        """A company card with its ``logo`` (a file in ``seed/marks/``, the company's own
        logo as staging holds it; D114) as the image's id."""
        row = dict(row)
        if isinstance(row.get("logo"), dict):
            row["logo"] = self.mark_image(row["logo"]).pk
        return row

    def mark_image(self, row: dict):
        """The seed symbol ``seed/marks/<file>`` as a Wagtail image, made once."""
        Image = get_image_model()
        image = Image.objects.filter(title=row["title"]).first()
        if image is None:
            with (SEED_DIR / "marks" / row["file"]).open("rb") as handle:
                image = Image(title=row["title"])
                image.file.save(row["file"], File(handle), save=False)
                image.save()
            self.changes += 1
        return image

    def document(self, row: dict):
        """The seed PDF ``seed/documents/<file>`` as a Wagtail document, made once."""
        Document = get_document_model()
        doc = Document.objects.filter(title=row["title"]).first()
        if doc is None:
            with (SEED_DIR / "documents" / row["file"]).open("rb") as handle:
                doc = Document(title=row["title"])
                doc.file.save(row["file"], File(handle), save=False)
                doc.save()
            self.changes += 1
        return doc

    def person(self, locale: Locale, row: dict) -> Person:
        """The person with this title (and office) in this language, created as "[Name]"
        when missing, or with the row's ``name`` and ``agreed`` (T54: a person who agreed in
        writing). A row an editor named is never changed; a blank phone or email is filled
        from the row (T51), and a "[Name]" from the row's name (T54)."""
        office = OfficePage.objects.filter(locale=locale, slug=row.get("office") or "-").first()
        person = Person.objects.filter(locale=locale, title=row["title"], office=office).first()
        if person is None:
            person = Person.objects.create(
                locale=locale,
                name=row.get("name") or "[Name]",
                agreed_to_be_named=bool(row.get("name") and row.get("agreed")),
                title=row["title"],
                office=office,
                bio=row.get("bio", ""),
                phone=row.get("phone", ""),
                email=row.get("email", ""),
            )
            self.changes += 1
            return person
        blanks = [n for n in ("phone", "email") if row.get(n) and not getattr(person, n)]
        for name in blanks:
            setattr(person, name, row[name])
        if row.get("name") and person.name == "[Name]":
            person.name = row["name"]
            person.agreed_to_be_named = bool(row.get("agreed"))
            blanks.append("name")
        if blanks:
            person.save()
            self.changes += 1
        return person

    # -- Complaints, Careers, Training (T23, D53) ---------------------------------------

    COMPLAINTS_FIELDS = (
        "intro",
        "complaint_title",
        "complaint_text",
        "appeal_title",
        "appeal_text",
        "steps_note",
        "form_text",
        "other_ways",
    )
    CAREERS_FIELDS = (
        "intro",
        "header_caption",
        "openings_note",
        "no_openings_text",
        "look_for_heading",
        "look_for",
        "photo_caption",
        "apply_text",
        "button_label",
        "privacy_note",
    )
    TRAINING_FIELDS = ("intro", "empty_text", "note")
    COURSE_FIELDS = (
        "summary",
        "level",
        "duration",
        "course_format",
        "prerequisites",
        "body",
        "certificate_text",
    )

    def seed_form_pages(self, locale: Locale, data: dict) -> None:
        """Complaints and Careers under About. Careers gets the roles of the seed while
        it has none; HR adds the others (T59, D103)."""
        about = AboutPage.objects.filter(locale=locale).first()
        if about is None:
            return
        item = data.get("complaints")
        if item:
            page, touch = self.child(
                about, ComplaintsPage, item["slug"], item["title"], live=True, show_in_menus=True
            )
            if touch:
                steps = [{"type": "step", "value": row} for row in item.get("steps", [])]
                self.fill_page(page, item, self.COMPLAINTS_FIELDS, streams=[("steps", steps)])
        item = data.get("careers")
        if item:
            page, touch = self.child(
                about, CareersPage, item["slug"], item["title"], live=True, show_in_menus=True
            )
            if touch:
                # T59 (D103): the open roles HR sent; filled only while the page has none.
                roles = [{"type": "opening", "value": row} for row in item.get("openings", [])]
                self.fill_page(page, item, self.CAREERS_FIELDS, streams=[("openings", roles)])
                self.fill_role_descriptions(page, item.get("openings", []))
        self.stdout.write(f"{locale.language_code}: complaints and careers checked")

    def fill_role_descriptions(self, page, rows: list[dict]) -> None:
        """T60 (D104): a seed role that is on the page with no full job description gets
        the seed's text; a description HR wrote is kept (D30)."""
        texts = {row["title"]: row["description"] for row in rows if row.get("description")}
        openings = list(page.openings.raw_data)
        changed = False
        for index, block in enumerate(openings):
            value = dict(block.get("value") or {})
            text = texts.get(value.get("title"))
            if text and not (value.get("description") or "").strip():
                value["description"] = text
                openings[index] = {**block, "value": value}
                changed = True
        if changed:
            page.openings = openings
            page.save_revision().publish()
            self.changes += 1

    def seed_training(self, locale: Locale, data: dict) -> None:
        """The catalogue under Home and the current site's ten courses (T43, D82); with no
        price or date a course shows "On request" (D84). The services hub's Training card
        goes to the catalogue (ServiceGroupPage.see_also)."""
        home = HomePage.objects.filter(locale=locale).first()
        if home is None:
            return
        index, touch = self.child(home, TrainingIndexPage, data["slug"], data["title"], live=True)
        if touch:
            self.fill_page(index, data, self.TRAINING_FIELDS)
        moved = self.load("courses.yaml").get("courses") or {}
        for item in data.get("courses", []):
            fields = {name: item[name] for name in ("kind", "standard") if name in item}
            page, _touch = self.child(
                index, CoursePage, item["slug"], item["title"], live=False, **fields
            )
            text = moved.get(item["slug"])
            # The current site's course text (T43, D82). It gives no price, date or
            # certificate text: the page shows "On request" and goes live; the publish
            # rule still asks an editor for them.
            if text and self.may_fill(page):
                self.fill_and_publish(page, text, self.COURSE_FIELDS)
        group = ServiceGroupPage.objects.filter(locale=locale, group="training").first()
        if group is not None and group.see_also_id is None and not group.has_unpublished_changes:
            group.see_also = index
            group.save_revision().publish()
            self.changes += 1
        self.stdout.write(f"{locale.language_code}: training checked")

    # -- Resources (T25, D56) ------------------------------------------------------

    def seed_resources(self, locale: Locale, data: dict) -> None:
        """The hub (in the menu: the header's "Resources"), the downloads library with
        its rows and the questions page, under Home. Download rows are made once (by
        title) and filled where blank; a document is found by its title."""
        home = HomePage.objects.filter(locale=locale).first()
        if home is None:
            return
        for key, model, fields in (
            ("hub", ResourcesPage, ("intro",)),
            ("downloads", DownloadsPage, ("intro", "note")),
            ("qa", QAPage, ("intro",)),
        ):
            item = data.get(key)
            if not item:
                continue
            page, touch = self.child(
                home, model, item["slug"], item["title"], live=True, show_in_menus=key == "hub"
            )
            if touch:
                self.fill_page(page, item, fields)
        if locale == Locale.get_default():
            Document = get_document_model()
            for order, row in enumerate((data.get("downloads") or {}).get("rows", [])):
                row = dict(row)
                title = row.pop("document", "")
                if isinstance(title, dict):  # T69: a seed PDF of its own, made here
                    document = self.document(title)
                else:
                    document = Document.objects.filter(title=title).first() if title else None
                if title and document is None:
                    self.stderr.write(f"download: no document {title}")
                    continue  # the PDF is seeded by its own page first
                path = row.pop("topic", "")
                if path:  # T69: the page that lists the row (D115)
                    row["topic"] = Page.objects.filter(
                        url_path=f"{home.url_path}{path.strip('/')}/"
                    ).first()
                values = {**row, "document": document, "sort_order": (order + 1) * 10}
                if values.get("date"):
                    values["date"] = datetime.date.fromisoformat(values["date"])
                item = Download.objects.filter(title=row["title"]).first()
                if item is None:
                    item = Download(**values)
                    item.full_clean()
                    item.save()
                    self.changes += 1
                    continue
                changed = [self.fill(item, name, value) for name, value in values.items()]
                if any(changed):
                    item.full_clean()
                    item.save()
        self.stdout.write(f"{locale.language_code}: resources checked")

    CONTACT_FIELDS = (
        "intro",
        "form_heading",
        "form_text",
        "button_label",
        "offices_heading",
        "offices_text",
    )

    def seed_contact(self, locale: Locale, data: dict) -> None:
        home = HomePage.objects.filter(locale=locale).first()
        if home is None:
            return
        page, touch = self.child(
            home, ContactPage, data["slug"], data["title"], live=True, show_in_menus=True
        )
        if touch:
            self.fill_page(page, data, self.CONTACT_FIELDS)
        self.stdout.write(f"{locale.language_code}: contact checked")

    CLIENT_AREA_FIELDS = (
        "intro",
        "share_heading",
        "share_text",
        "sections_heading",
        "process_heading",
        "offices_heading",
        "offices_text",
        "request_heading",
        "request_text",
        "button_label",
    )

    def seed_client_area(self, locale: Locale, data: dict) -> None:
        home = HomePage.objects.filter(locale=locale).first()
        if home is None:
            return
        page, touch = self.child(
            home, ClientAreaPage, data["slug"], data["title"], live=True, show_in_menus=False
        )
        if touch:
            steps = [{"type": "step", "value": step} for step in data.get("process") or []]
            self.fill_page(page, data, self.CLIENT_AREA_FIELDS, streams=[("process", steps)])
        self.stdout.write(f"{locale.language_code}: client area checked")

    # -- request questions and routing (T17, D41) -------------------------------------

    def seed_requests(self) -> None:
        data = self.load("requests.yaml")
        if not data:
            return
        self.seed_schemas(data.get("schemas") or {}, data.get("programs") or {})
        self.seed_schema_translations(data.get("schemas") or {}, data.get("programs") or {})
        self.seed_routing(data.get("routing") or [])
        for page in CareersPage.objects.all():  # T59 (D103): the role list of the form
            if sync_role_question(page):
                self.changes += 1

    def seed_schemas(self, schemas: dict, programs: dict) -> None:
        """A RequestSchema in the default language for every service group, service
        and program page (key from its "contact" or "checklist" part, default "quote"; a
        program adds its own questions from ``programs``) and for "something else". An
        existing schema keeps its questions unless ``--reset``."""
        locale = Locale.get_default()
        topics = [None]
        topics += ServiceGroupPage.objects.filter(locale=locale).order_by("path")
        topics += ServicePage.objects.filter(locale=locale).order_by("path")
        topics += ProgramPage.objects.filter(locale=locale).order_by("path")
        topics += ComplaintsPage.objects.filter(locale=locale)
        topics += CareersPage.objects.filter(locale=locale)
        topics += CoursePage.objects.filter(locale=locale).order_by("path")
        topics += ClientAreaPage.objects.filter(locale=locale)
        for topic in topics:
            key = self.schema_key(topic)
            if key not in schemas:
                self.stderr.write(f"request schema: no questions '{key}' in requests.yaml")
                continue
            rows = list(schemas[key])
            if isinstance(topic, ProgramPage):
                rows += programs.get(topic.slug, [])
            questions = json.dumps([self.question(row) for row in rows])
            schema = RequestSchema.objects.filter(topic=topic, locale=locale).first()
            if schema is None:
                RequestSchema.objects.create(topic=topic, locale=locale, questions=questions)
                self.changes += 1
            elif self.reset:
                schema.questions = questions
                schema.save()
                self.changes += 1

    @staticmethod
    def schema_key(topic) -> str:
        form = {
            ComplaintsPage: "complaint",
            CareersPage: "application",
            CoursePage: "course_register",
            ClientAreaPage: "callback",
        }.get(type(topic))
        if form:
            return form
        part = {ServicePage: "contact", ProgramPage: "checklist"}.get(type(topic))
        if part:
            for block in topic.parts:
                if block.block_type == part and block.value.get("schema"):
                    return block.value["schema"]
        return "program_request" if isinstance(topic, ProgramPage) else "quote"

    @staticmethod
    def question(row: dict) -> dict:
        value = {
            "key": row["key"],
            "label": row["label"],
            "help": row.get("help", ""),
            "required": bool(row.get("required")),
        }
        if row["type"] in ("single", "multi"):
            value["options"] = [
                {
                    "key": option["key"],
                    "label": option["label"],
                    "reveals": option.get("reveals") or {"key": "", "label": ""},
                }
                for option in row["options"]
            ]
        return {"type": row["type"], "value": value}

    def seed_routing(self, rows: list) -> None:
        """One RoutingRule per row, matched by name and priority. A blank email is
        filled from the row (or its office's real address); ``--reset`` rewrites the
        address and the conditions. With the setting ``SEED_ROUTING_EMAIL`` (staging)
        that address is written instead (D61, D103)."""
        offices = {row["slug"]: row for row in self.load("offices.yaml").get("offices", [])}
        for row in rows:
            email = row.get("email") or offices.get(row.get("office"), {}).get("email", "")
            email = email if self.is_email(email) else ""
            # D61, D103: on staging every address the seed writes is the test address.
            if email and getattr(settings, "SEED_ROUTING_EMAIL", ""):
                email = settings.SEED_ROUTING_EMAIL
            rule = RoutingRule.objects.filter(name=row["name"], priority=row["priority"]).first()
            office = OfficePage.objects.filter(
                locale=Locale.get_default(), slug=row.get("office") or "-"
            ).first()
            if rule is None:
                rule = RoutingRule(name=row["name"], priority=row["priority"])
            elif not self.reset:
                changed = False
                if email and not rule.email:
                    rule.email = email
                    changed = True
                if office is not None and rule.page_id is None:
                    rule.page = office
                    changed = True
                if changed:
                    rule.save()
                    self.changes += 1
                continue
            rule.email = email
            rule.page = office
            rule.save()
            rule.conditions.all().delete()
            for field, value in (row.get("when") or {}).items():
                RoutingCondition.objects.create(rule=rule, field=field, value=str(value))
            self.changes += 1

    @staticmethod
    def is_email(value: str) -> bool:
        try:
            validate_email(value)
        except ValidationError:
            return False
        return True

    # -- redirects (T8; the rows come in T30) ----------------------------------------

    def seed_redirects(self) -> None:
        """One Redirect per ``seed/redirects.csv`` row, for all sites, permanent. The new
        path is a site path (``/en/services/``, resolved to its page, so the redirect
        follows a later move) or a full ``https://`` URL.

        A row may name a ``fallback`` (T30, D62): while the new page is not live the
        redirect goes there, and a later run moves it to the new page once it is live.
        A redirect an editor changed (it points neither to the fallback nor to the new
        page) is left alone."""
        path = SEED_DIR / "redirects.csv"
        if not path.exists():
            return
        with path.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        for row in rows:
            old_path = Redirect.normalise_path(row["old_path"].strip())
            target = self.redirect_target(row["new_path"].strip())
            fallback = self.redirect_target((row.get("fallback") or "").strip())
            if target is None and fallback is None:
                self.stderr.write(f"redirect {old_path}: no page at {row['new_path']}")
                continue
            ready = isinstance(target, str) or (target is not None and target.live)
            chosen = target if ready or fallback is None else fallback
            redirect = Redirect.objects.filter(old_path=old_path, site=None).first()
            if redirect is None:
                Redirect.add_redirect(old_path, redirect_to=chosen, is_permanent=True)
                self.changes += 1
            elif (
                ready
                and isinstance(fallback, Page)
                and isinstance(target, Page)
                and redirect.redirect_page_id == fallback.pk
            ):
                redirect.redirect_page = target
                redirect.save()
                self.changes += 1
        if rows:
            self.stdout.write(f"redirects: {len(rows)} row(s) checked")

    def redirect_target(self, new_path: str):
        """The page at a site path such as ``/en/services/``, or a full URL as given
        (None for an empty path)."""
        if not new_path:
            return None
        if new_path.startswith(("https://", "http://")):
            return new_path
        code, _, rest = new_path.strip("/").partition("/")
        home = HomePage.objects.filter(locale__language_code=code).first()
        if home is None:
            return None
        url_path = home.url_path + (rest + "/" if rest else "")
        return Page.objects.filter(url_path=url_path).first()
