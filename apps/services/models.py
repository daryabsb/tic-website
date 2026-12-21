"""Services (master plan 03; proposal 01 §5.3, §6; design B-Services*, B-Service-PSI).

- ``ServiceIndexPage``: the hub, one per language under Home. Lists each group with its
  live services.
- ``ServiceGroupPage``: one of the seven groups, its service cards and the "how it is
  done" band.
- ``ServicePage``: the eleven parts (``apps.services.blocks``). Publishing is refused
  without the intro, the eleven parts in order and part 01; any other part may stay
  empty and is then not drawn (``apps.services.rules``; D26, made softer in D84).
- ``Partner``: a partner laboratory or subcontractor, named on a testing page
  (proposal 01 §5.3 note 1).
"""

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _
from wagtail import blocks
from wagtail.admin.forms import WagtailAdminPageForm
from wagtail.admin.panels import FieldPanel, MultiFieldPanel, PageChooserPanel
from wagtail.fields import StreamField
from wagtail.models import Page
from wagtail.search import index
from wagtail.snippets.models import register_snippet
from zeneon_cms.core.text import ScriptNormalisationMixin

from apps.pages.describe import DescribedPage
from apps.pages.facts import fact_cell, facts_panel, note_field, value_field
from apps.pages.models import _image, _translatable
from apps.resources.models import Download
from apps.resources.parts import DownloadsPart
from apps.services.blocks import PART_BLOCK_COUNTS, PART_NAMES, PART_TITLES, SERVICE_PARTS
from apps.services.rules import part_has_content, service_page_problems


class Partner(models.Model):
    """A partner laboratory or subcontractor. Every field is required: a testing page
    names the laboratory, where it is, and under which accreditation number."""

    name = models.CharField(_("name"), max_length=160)
    location = models.CharField(_("location"), max_length=120, help_text=_("City, country"))
    accreditation_body = models.CharField(
        _("accreditation body"), max_length=80, help_text=_("e.g. NABL, EIAC")
    )
    accreditation_number = models.CharField(_("accreditation number"), max_length=60)
    scope = models.CharField(
        _("scope"), max_length=240, help_text=_("What they test for us, e.g. 'Food chemistry'")
    )

    panels = [
        FieldPanel("name"),
        FieldPanel("location"),
        FieldPanel("accreditation_body"),
        FieldPanel("accreditation_number"),
        FieldPanel("scope"),
    ]

    class Meta:
        verbose_name = _("partner laboratory")
        verbose_name_plural = _("partner laboratories")
        ordering = ["name"]

    def __str__(self):
        return f"{self.name}, {self.location}"


register_snippet(Partner)


GROUPS = [
    ("inspection", _("Inspection")),
    ("testing", _("Testing")),
    ("certification", _("Certification")),
    ("programs", _("Certificate of Conformity (CoC) Programs")),
    ("audits", _("Audits")),
    ("training", _("Training")),
    ("sustainability", _("Sustainability")),
]


def _header_panel():
    return MultiFieldPanel(
        [FieldPanel("header_image"), FieldPanel("header_image_alt"), FieldPanel("header_caption")],
        heading=_("Page header"),
    )


class _HeaderFields(DescribedPage, models.Model):
    """The page head of PageHead.dc.html: a real photo (or the grey plate) with its red
    caption bar, and the intro sentence."""

    intro = models.TextField(_("intro"), max_length=600, blank=True)
    header_image = _image(_("header photo"))
    header_image_alt = models.CharField(_("header photo alt text"), max_length=200, blank=True)
    header_caption = models.CharField(
        _("header caption"),
        max_length=80,
        blank=True,
        help_text=_("The red caption bar: place and subject, e.g. 'Sharjah · Container loading'."),
    )

    class Meta:
        abstract = True


class ServiceIndexPage(ScriptNormalisationMixin, _HeaderFields, Page):  # noqa: DJ008 (Page gives __str__)
    parent_page_types = ["pages.HomePage"]
    subpage_types = ["services.ServiceGroupPage"]
    max_count_per_parent = 1
    template = "services/service_index.html"

    override_translatable_fields = _translatable(
        "intro", "header_image_alt", "header_caption", synchronised=("header_image",)
    )

    content_panels = [*Page.content_panels, FieldPanel("intro"), _header_panel()]
    search_fields = [*Page.search_fields, index.SearchField("intro")]

    class Meta:
        verbose_name = _("service index")

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        context["groups"] = [
            (group, group.get_children().live().public().specific())
            for group in self.get_children().live().public().specific()
        ]
        # Jump row (T39, D77): a link to every group on the page.
        context["jump"] = [{"title": g.title, "anchor": g.slug} for g, _s in context["groups"]]
        context["group_pages"] = [g for g, _s in context["groups"]]
        return context


class ServiceGroupPage(ScriptNormalisationMixin, _HeaderFields, Page):  # noqa: DJ008 (Page gives __str__)
    group = models.CharField(_("group"), max_length=20, choices=GROUPS)
    summary = models.CharField(
        _("summary"),
        max_length=300,
        blank=True,
        help_text=_("One sentence on the services hub."),
    )
    link_label = models.CharField(
        _("link label"),
        max_length=60,
        blank=True,
        help_text=_("On the hub, e.g. 'All inspection services'."),
    )
    see_also = models.ForeignKey(
        "wagtailcore.Page",
        verbose_name=_("link to"),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text=_(
            "Programs and Training have their own sections: the hub link goes there. "
            "Blank: it goes to this page."
        ),
    )
    how_heading = models.CharField(
        _("'how it is done' heading"),
        max_length=120,
        blank=True,
        help_text=_("e.g. 'How inspection is done at TIC'."),
    )
    how_points = StreamField(
        [("point", blocks.CharBlock(label=_("point"), max_length=300))],  # 300: T46, D89
        blank=True,
        verbose_name=_("'how it is done' points"),
    )

    parent_page_types = ["services.ServiceIndexPage"]
    subpage_types = ["services.ServicePage"]
    template = "services/service_group.html"

    override_translatable_fields = _translatable(
        "intro",
        "header_image_alt",
        "header_caption",
        "summary",
        "link_label",
        "how_heading",
        "how_points",
        synchronised=("header_image", "group", "see_also"),
    )

    content_panels = [
        *Page.content_panels,
        FieldPanel("group"),
        FieldPanel("intro"),
        _header_panel(),
        MultiFieldPanel(
            [FieldPanel("summary"), FieldPanel("link_label"), PageChooserPanel("see_also")],
            heading=_("On the services hub"),
        ),
        MultiFieldPanel(
            [FieldPanel("how_heading"), FieldPanel("how_points")],
            heading=_("How it is done"),
        ),
    ]

    search_fields = [
        *Page.search_fields,
        index.SearchField("intro"),
        index.SearchField("summary"),
        index.SearchField("how_points"),
    ]

    class Meta:
        verbose_name = _("service group")

    @property
    def hub_link(self):
        return self.see_also or self

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        context["services"] = self.get_children().live().public().specific()
        return context


class ServicePageForm(WagtailAdminPageForm):
    """Refuses publish and submit-for-review while the page breaks the publish rule.
    "Save draft" runs with deferred validation and is always allowed (D26)."""

    def clean(self):
        cleaned = super().clean()
        if self.is_deferred_validation:
            return cleaned
        problems = service_page_problems(intro=cleaned.get("intro"), parts=cleaned.get("parts"))
        if problems:
            raise ValidationError(problems)
        return cleaned


FACT_FIELDS = tuple(
    f"fact_{name}{end}"
    for name in ("where", "on_site", "report", "standards")
    for end in ("", "_note")
)


class ServicePage(ScriptNormalisationMixin, _HeaderFields, Page):  # noqa: DJ008 (Page gives __str__)
    summary = models.CharField(
        _("summary"),
        max_length=240,
        blank=True,
        help_text=_("One sentence on the group's service cards."),
    )
    card_caption = models.CharField(
        _("card caption"),
        max_length=40,
        blank=True,
        help_text=_("Caption bar on the card photo, e.g. 'Factory'."),
    )
    talk_label = models.CharField(
        _("second button"),
        max_length=60,
        blank=True,
        default="Talk to an inspector",
        help_text=_("Dark button under the intro, to the contact page. Blank: no button."),
    )
    partner_lab = models.ForeignKey(
        Partner,
        verbose_name=_("partner laboratory"),
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="service_pages",
        help_text=_("On a testing page: who does the analysis."),
    )
    parts = StreamField(
        SERVICE_PARTS,
        block_counts=PART_BLOCK_COUNTS,
        blank=True,
        verbose_name=_("the eleven parts"),
        help_text=_(
            "Each part once, in order 01 to 11. Part 01 is needed to publish. "
            "A part you leave empty is not shown on the page."
        ),
    )
    # Facts bar (T39, D77): Where · On site · Report · Standards.
    fact_where = value_field(_("where"))
    fact_where_note = note_field(_("where: small line"))
    fact_on_site = value_field(_("time on site"))
    fact_on_site_note = note_field(_("time on site: small line"))
    fact_report = value_field(_("report"))
    fact_report_note = note_field(_("report: small line"))
    fact_standards = value_field(_("standards"))
    fact_standards_note = note_field(_("standards: small line"))

    parent_page_types = ["services.ServiceGroupPage"]
    subpage_types = []
    template = "services/service_page.html"
    base_form_class = ServicePageForm

    override_translatable_fields = _translatable(
        "intro",
        "header_image_alt",
        "header_caption",
        "summary",
        "card_caption",
        "talk_label",
        "parts",
        *FACT_FIELDS,
        synchronised=("header_image", "partner_lab"),
    )

    content_panels = [
        *Page.content_panels,
        FieldPanel("intro"),
        _header_panel(),
        facts_panel(*FACT_FIELDS),
        MultiFieldPanel(
            [FieldPanel("summary"), FieldPanel("card_caption"), FieldPanel("talk_label")],
            heading=_("Cards and buttons"),
        ),
        FieldPanel("partner_lab"),
        FieldPanel("parts"),
    ]

    search_fields = [
        *Page.search_fields,
        index.SearchField("intro"),
        index.SearchField("summary"),
        index.SearchField("parts"),
    ]

    class Meta:
        verbose_name = _("service page")

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        # A part with nothing in it is not drawn and is not in "On this page" (T43, D82).
        context["parts"] = parts = [
            block for block in self.parts if part_has_content(block.block_type, block.value)
        ]
        # T69 (D115): the Download rows of this page, drawn after the standards.
        rows = Download.for_page(self)
        if rows:
            last = PART_NAMES.index("standards")
            at = sum(1 for b in parts if PART_NAMES.index(b.block_type) <= last)
            parts.insert(at, DownloadsPart(rows))
        titles = {**PART_TITLES, "downloads": _("Policies, procedures and forms")}
        context["toc"] = [
            (block.block_type, titles[block.block_type])
            for block in parts
            if block.block_type in titles
        ]
        context["contact"] = next(
            (block.value for block in self.parts if block.block_type == "contact"), None
        )
        # The contact page of this language (T26). The home page is the locale root.
        home = self.get_ancestors().filter(depth=2).first()
        context["contact_href"] = f"{home.url}contact/" if home else ""
        # A page with none of the eight fact texts draws no facts bar (T43, D82): four
        # bracketed cells say nothing. With one fact, the others keep their bracket (D77).
        has_fact = any(getattr(self, name) for name in FACT_FIELDS)
        context["facts"] = self.facts if has_fact else []
        return context

    @property
    def facts(self):
        return [
            fact_cell(_("Where"), self.fact_where, _("offices"), self.fact_where_note),
            fact_cell(_("On site"), self.fact_on_site, _("days on site"), self.fact_on_site_note),
            fact_cell(_("Report"), self.fact_report, _("report time"), self.fact_report_note),
            fact_cell(
                _("Standards"), self.fact_standards, _("standards"), self.fact_standards_note
            ),
        ]


# -- the Sustainability hub (T63, D107) ----------------------------------------------

ESG_ICONS = [
    ("strategy", _("Strategy (chart)")),
    ("assurance", _("Assurance (shield)")),
    ("report", _("Report (document)")),
    ("carbon", _("Carbon (CO2 cloud)")),
    ("cycle", _("Life cycle (arrows)")),
    ("people", _("People (social)")),
    ("rating", _("Rating (medal)")),
    ("globe", _("Globe (trade)")),
    # T64: the services of the v2 content (Mikin, Dec 17, 2026).
    ("target", _("Target (net-zero)")),
    ("chain", _("Chain (supply chain)")),
    ("cart", _("Cart (procurement)")),
    ("factory", _("Factory (CBAM)")),
    ("recycle", _("Recycle (circularity)")),
    ("building", _("Building (green building)")),
    ("box", _("Box (packaging)")),
    ("tree", _("Tree (deforestation)")),
    ("thermometer", _("Thermometer (climate risk)")),
    ("drop", _("Drop (water)")),
    ("magnifier", _("Magnifier (verification)")),
    ("doccheck", _("Checked document (report assurance)")),
    ("tag", _("Tag (claims)")),
    ("gauge", _("Gauge (environmental data)")),
    ("clipboard", _("Clipboard (audit)")),
]


class EsgTileBlock(blocks.StructBlock):
    page = blocks.PageChooserBlock(label=_("service page"), page_type="services.ServicePage")
    icon = blocks.ChoiceBlock(label=_("icon"), choices=ESG_ICONS)

    class Meta:
        icon = "pick"
        label = _("Service tile")


class EsgSectionBlock(blocks.StructBlock):
    heading = blocks.CharBlock(label=_("heading"), max_length=80)
    text = blocks.TextBlock(label=_("text"), max_length=400, required=False)
    tiles = blocks.ListBlock(EsgTileBlock(), label=_("tiles"), default=[])

    class Meta:
        icon = "list-ul"
        label = _("Section")


class EsgPointBlock(blocks.StructBlock):
    title = blocks.CharBlock(label=_("title"), max_length=60)
    text = blocks.CharBlock(label=_("text"), max_length=200, required=False)

    class Meta:
        icon = "tick"
        label = _("Point")


class SustainabilityPage(ScriptNormalisationMixin, _HeaderFields, Page):  # noqa: DJ008 (Page gives __str__)
    """The Sustainability hub in the top menu (T63, D107; Mikin and Cion, Dec 17, 2026):
    a tile for each sustainability service, an icon and its name, in two sections
    (advisory; assurance and verification), like the CoC programs hub. The service
    pages stay under Services > Sustainability, so the request form, routing and the
    industry cards keep their group."""

    sections = StreamField([("section", EsgSectionBlock())], blank=True, verbose_name=_("sections"))
    separation_note = models.CharField(
        _("separation note"),
        max_length=600,
        blank=True,
        help_text=_("Under the tiles: advisory and assurance are kept apart (proposal 01)."),
    )
    why_heading = models.CharField(_("'why us' heading"), max_length=80, blank=True)
    why_points = StreamField(
        [("point", EsgPointBlock())], blank=True, verbose_name=_("'why us' points")
    )

    parent_page_types = ["pages.HomePage"]
    subpage_types: list[str] = []
    max_count_per_parent = 1
    template = "services/sustainability_page.html"

    override_translatable_fields = _translatable(
        "intro",
        "header_image_alt",
        "header_caption",
        "sections",
        "separation_note",
        "why_heading",
        "why_points",
        synchronised=("header_image",),
    )

    content_panels = [
        *Page.content_panels,
        FieldPanel("intro"),
        _header_panel(),
        FieldPanel("sections"),
        FieldPanel("separation_note"),
        MultiFieldPanel([FieldPanel("why_heading"), FieldPanel("why_points")], heading=_("Why us")),
    ]
    search_fields = [*Page.search_fields, index.SearchField("intro")]

    class Meta:
        verbose_name = _("sustainability hub")

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        context["esg_sections"] = [
            {
                "heading": block.value["heading"],
                "text": block.value["text"],
                "tiles": [
                    {"page": tile["page"].specific, "icon": tile["icon"]}
                    for tile in block.value["tiles"]
                    if tile["page"] is not None and tile["page"].live
                ],
            }
            for block in self.sections
        ]
        return context
