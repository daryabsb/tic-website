# Client area page Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A real page at `/<lang>/client-area/` (today a 404): share block with QR code (first on phones), links to the site's sections, the service process, the offices by country, and a "contact me" request routed by country.

**Architecture:** A new Wagtail page type `ClientAreaPage` in `apps/pages`, seeded by `seed_site` like `ContactPage`. Its button opens the core request form with the page as topic (D53: no form on a cached page); `apps/services/intake.form_kind` returns `"callback"` for it, and its question set `callback` holds the country question, so the existing country routing rules apply. The QR is an inline SVG made on the server by `segno`; Copy and Share are one small JS module.

**Tech Stack:** Django 5.2, Wagtail, zeneon-cms requests (pinned), segno (new), pytest on stms-data.

**Spec:** `docs/superpowers/specs/2026-12-08-client-area-design.md`

## Global Constraints

- Ticket T53, decision D97, branch `gate4/T53-client-area`. Gate: `bash scripts/ci.sh` on stms-data (never GitHub Actions); fast checks on the VM first.
- No inline styles, no utility classes; semantic classes in `static/css/site.css`. Square corners, red under 10 %. QR black on white.
- No outside script, font or service (must load in mainland China). No social share widgets.
- Nothing invented: seeded copy only says what the site already says ("within one working day" is the existing promise).
- Company name "TIC Quality Control", then "TIC". "Program", not "programme".
- Staging mail to the test address only (D61). Arabic off until after launch: the page is English only now; fields are translatable.
- The seed fills blanks only (D15); staging needs no manual edit because the page is new.

## Review Focus

1. A visitor without JavaScript: the QR, the URL text, the WhatsApp and email links still work; Copy/Share buttons are hidden, not broken. → Task 3 test `test_share_works_without_javascript`.
2. A phone visitor: the share block is the first section in the HTML source (phones show source order). → Task 3 test `test_share_block_comes_first`.
3. The QR encodes the page's public URL, not a request host header (a forged Host must not change it). → Task 3 test `test_qr_encodes_the_page_full_url`.
4. A callback with country "india" reaches the Noida rule; with "other" it reaches the head office. → Task 2 tests.
5. The page with no live offices (fresh locale) still renders without errors. → Task 1 test `test_page_renders_without_offices`.

---

### Task 1: The page type, its seed and its template

**Files:**
- Modify: `apps/pages/models.py` (new `ClientAreaPage`, after `GroupPage`)
- Create: `apps/pages/migrations/0006_clientareapage.py` (makemigrations on the VM)
- Modify: `apps/pages/management/commands/seed_site.py` (`seed_client_area`, `CLIENT_AREA_FIELDS`; call after `seed_contact`)
- Modify: `seed/en.yaml` (top-level `client_area:` block after `contact:`)
- Create: `templates/pages/client_area_page.html`
- Modify: `static/css/site.css` (section `/* Client area (T53, D97) */`)
- Test: `tests/test_t53_client_area.py`

**Interfaces:**
- Produces: `ClientAreaPage(DescribedPage, ScriptNormalisationMixin, Page)`; fields `intro` (TextField 600), `share_heading` (Char 80), `share_text` (Text 300), `sections_heading` (Char 80), `process_heading` (Char 80), `process` (StreamField of `step` StructBlock: `title` Char 80, `text` Text 300), `offices_heading` (Char 80), `offices_text` (Text 400), `request_heading` (Char 80), `request_text` (Text 400), `button_label` (Char 40). `parent_page_types = ["pages.HomePage"]`, `subpage_types = []`, `max_count_per_parent = 1`, translatable like `ContactPage`. Context: `offices_by_country` = list of `(country, [OfficePage…])`, head office's country first, then by country name; live, public, same locale. `show_in_menus=False`.
- Seed copy (`seed/en.yaml`, `client_area:`): slug `client-area`, title `Client area`; intro "Everything in one place: share TIC, find the right section, see how a service works, and ask us to contact you."; share heading "Share this page", text "Scan the code or send the link to a colleague or a supplier."; sections heading "Find what you need"; process heading "How every service works"; steps:
  1. "Send a request" / "Tell us what you need and where. The form goes to the office for your country."
  2. "Get the scope and the quote" / "A named person answers within one working day."
  3. "We inspect, test or audit" / "Our inspectors and laboratories do the work at the place and time agreed."
  4. "Receive the report or certificate" / "You get the documents for your buyer, your bank or the authority."
  5. "Anyone can check it" / "Every certificate can be checked on our Verify page."
  offices heading "Reach us", text "Pick your country. Each office page lists its phone, WhatsApp or WeChat, and its address."; request heading "Ask us to contact you", text "Leave your name, email and country. The office for your country calls or emails you back.", button "Ask us to contact you".
- Template sections, in this source order: `share` (Task 3 fills it; Task 1 renders the heading and text only), `sections` (links to the live Services index, Industries index, Programs index, Verify page, Contact page, found by type and locale; a missing one is left out), `process` (an `<ol>`; step 1 links to `{% request_url page %}`, step 5 to the Verify page), `offices` (per country an `<h3>` and links to office pages; then a link to the Contact page), `request` (heading, text, button to `{% request_url page %}`).

- [ ] **Step 1: Write the failing tests**

```python
def test_the_client_area_comes_from_the_seed(client, seeded):
    page = ClientAreaPage.objects.get(locale__language_code="en")
    assert page.url == "/en/client-area/" and page.live and not page.show_in_menus
    html = client.get("/en/client-area/").content.decode()
    assert "How every service works" in html and "Anyone can check it" in html
    assert f'href="/en/request/?topic={page.pk}"' in html
    for path in ("/en/services/", "/en/industries/", "/en/verify/", "/en/contact/"):
        assert f'href="{path}"' in html

def test_offices_are_grouped_by_country_head_office_first(client, seeded):
    html = client.get("/en/client-area/").content.decode()
    assert html.index("United Arab Emirates") < html.index("India") < html.index("Saudi Arabia")
    assert 'href="/en/offices/gandhidham/"' in html and 'href="/en/offices/noida/"' in html

def test_page_renders_without_offices(client, seeded):
    OfficePage.objects.update(live=False)
    assert client.get("/en/client-area/").status_code == 200

def test_the_header_link_is_no_longer_a_404(client, seeded):
    assert client.get("/en/client-area/").status_code == 200
```
(Local fixture `seeded` = `seeded_home`, as in `tests/test_t51_india_lab.py`. Check the real office URLs in `seed/offices.yaml` before fixing the paths.)

- [ ] **Step 2: Run on the VM; expect FAIL** (`ClientAreaPage` not defined).
- [ ] **Step 3: Implement** model, migration (`python manage.py makemigrations pages -n clientareapage` in the container), seed, template, CSS. Seed: `seed_client_area(locale, data)` mirrors `seed_contact` (`self.child(home, ClientAreaPage, …, live=True, show_in_menus=False)`, `fill_page` with `CLIENT_AREA_FIELDS`, the `process` stream filled only when empty).
- [ ] **Step 4: Run the test file, `ruff check .`, `ruff format --check .`, `makemigrations --check`, `arabic_frame` on the VM; expect PASS.**
- [ ] **Step 5: Commit** `T53: the client area page, its seed and template (D97)`.

### Task 2: The "contact me" request, routed by country

**Files:**
- Modify: `apps/services/intake.py` (`form_kind`: `ClientAreaPage` → `"callback"`)
- Modify: `apps/pages/templatetags/tic.py` (`request_head`: `"callback"` → title "Ask us to contact you", lead "Leave your details. The office for your country calls or emails you back.")
- Modify: `apps/pages/management/commands/seed_site.py` (`seed_schemas` topics += `ClientAreaPage` of the default locale; `schema_key`: `ClientAreaPage` → `"callback"`)
- Modify: `seed/requests.yaml` (`schemas.callback`: the same `country` question as `quote`, nothing else)
- Test: `tests/test_t53_client_area.py`

**Interfaces:**
- Consumes: `ClientAreaPage` (Task 1).
- Produces: `form_kind(page) == "callback"`; `routing_facts` returns `{"form": "callback"}` (unchanged code path); the country answer matches the existing country rules.

- [ ] **Step 1: Write the failing tests** (reuse `send`, `staff_mail` helpers from `tests/test_forms_pages.py`; import them or copy the minimal helper):

```python
def test_the_form_from_the_client_area_asks_for_the_country(client, seeded):
    page = ClientAreaPage.objects.get(locale__language_code="en")
    form = client.get(f"/en/request/?topic={page.pk}").content.decode()
    assert "Ask us to contact you" in form and "Your country" in form

def test_a_callback_from_india_reaches_the_noida_office(client, seeded, passed_captcha, django_capture_on_commit_callbacks):
    page = ClientAreaPage.objects.get(locale__language_code="en")
    with django_capture_on_commit_callbacks(execute=True):
        send(client, page, country="india")
    sub = Submission.objects.get()
    assert sub.routed_rule.name == "Noida office"  # or the routed_email of that rule

def test_a_callback_from_another_country_reaches_the_head_office(client, seeded, passed_captcha, django_capture_on_commit_callbacks):
    page = ClientAreaPage.objects.get(locale__language_code="en")
    with django_capture_on_commit_callbacks(execute=True):
        send(client, page, country="other", country_other="Kenya")
    assert Submission.objects.get().routed_email == "info@ticqc.com"
```
(Use the field the Submission model really has for the matched rule; check `zeneon_cms.requests.models`. Name and email required, organisation and phone optional: the global `required_fields` already says so.)

- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement** the four changes above.
- [ ] **Step 4: Run the T53 tests and `tests/test_forms_pages.py`; expect PASS.**
- [ ] **Step 5: Commit** `T53: the client area request asks the country and is routed by it`.

### Task 3: The share block with the QR code

**Files:**
- Modify: `requirements/base.in` (`segno`), then recompile `base.txt`, `dev.txt`, `prod.txt` on the VM with the `uv pip compile` line at the top of each file
- Create: `apps/pages/templatetags/share.py` (or add to `tic.py`): `qr_svg(url: str) -> SafeString`
- Create: `static/js/share.js`
- Modify: `templates/pages/client_area_page.html` (the share section), `static/css/site.css`
- Test: `tests/test_t53_client_area.py`

**Interfaces:**
- Produces: `{% qr_svg url %}` → `segno.make(url, error="m").svg_inline(scale=…, svgclass="share__qr", dark="#000", light="#fff", title=…)` marked safe. `url` is `page.full_url` (the Wagtail site's root URL, never the request Host).
- Share section markup: `<section id="share" class="share">` with the heading, the text, the SVG, the URL in a `<code class="share__url">`, links `https://wa.me/?text=<urlencoded url>` and `mailto:?subject=TIC%20Quality%20Control&body=<urlencoded url>`, and two buttons `data-share="copy"` and `data-share="native"` that carry the `hidden` attribute; `share.js` (type="module", in `{% block body_end %}` like `verify.js`) removes `hidden` from Copy when `navigator.clipboard` exists and from Share when `navigator.share` exists, and shows "Link copied" in an `aria-live="polite"` span.
- Layout: under 1280 px the share section is first (source order). From 1280 px the page is a two-column grid: main column left, share section right, `grid-row: 1 / span 5`.

- [ ] **Step 1: Write the failing tests**

```python
def test_share_block_comes_first(client, seeded):
    html = client.get("/en/client-area/").content.decode()
    main = html[html.index("<main"):]
    assert main.index('id="share"') < main.index("How every service works")

def test_qr_encodes_the_page_full_url(client, seeded):
    page = ClientAreaPage.objects.get(locale__language_code="en")
    html = client.get("/en/client-area/", HTTP_HOST="localhost").content.decode()
    assert '<svg class="share__qr"' in html
    assert page.full_url in html  # the URL text under the code

def test_share_works_without_javascript(client, seeded):
    page = ClientAreaPage.objects.get(locale__language_code="en")
    html = client.get("/en/client-area/").content.decode()
    assert f"https://wa.me/?text={quote(page.full_url, safe='')}" in html
    assert "mailto:?subject=" in html
    assert 'data-share="copy" hidden' in html and 'data-share="native" hidden' in html
    assert "js/share" in html
```
Also unit-test `qr_svg` decodes: skip (segno is trusted); assert the SVG has a `<path`.

- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement**: add segno, recompile requirements on the VM, the tag, the template section, `share.js`, CSS (`.share`, `.share__qr` 200 px square on phones, 180 px in the side column, `.share__url`, `.share__actions`).
- [ ] **Step 4: Run the T53 tests, ruff, `arabic_frame`; expect PASS.**
- [ ] **Step 5: Commit** `T53: share the client area by QR code and link`.

### Task 4: Records, gate, staging

**Files:**
- Modify: `docs/masterplan/DECISIONS.md` (D97 after D96), `docs/masterplan/TICKETS.md` (row 53), the spec status line
- Map issue #2 (guard the body file), issue for T53

- [ ] **Step 1:** Open issue "T53 Client area page" with the spec summary; D97 and row 53 written.
- [ ] **Step 2:** Full gate `bash scripts/ci.sh` under nohup; expect `== GREEN` and `seed_site: 0 change(s)`.
- [ ] **Step 3:** PR, GREEN comment, merge, `bash scripts/deploy-staging.sh`; expect `== deployed <sha>`.
- [ ] **Step 4:** On staging: `/en/client-area/` returns 200; the QR scans on a phone to `https://staging.ticqc.ae/en/client-area/` (Darya scans); the header "Client area" link opens it; a test callback (country India) goes to the test mailbox only.
- [ ] **Step 5:** Resolution on the issue, close it, map #2 line, row 53 ✅.
