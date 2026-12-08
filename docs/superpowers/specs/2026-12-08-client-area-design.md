# Client area page — design (Dec 8, 2026)

## Why
The header and the menu link to `/<lang>/client-area/`, but this URL gives a 404. Darya wants
a real page at that URL. The page is a hub that sends clients and staff to the important parts
of the site. It also lets people share the site, so that more people know about TIC.

The real client area with a login is still Phase 3 (plan 00). This page holds the URL until then.

## Goals
- One page at `/en/client-area/` that answers four questions: how do I reach TIC, how does
  a service work, how do I ask TIC to contact me, and how do I share this page.
- On a phone, the QR code and the share actions come first, so a person can scan the page
  or share it in a few seconds.
- Links to the main sections: Services, Industries, Programs, Verify, Offices, Contact.

## Non-goals
- No login, no client accounts, no client documents (Phase 3).
- No newsletter list and no marketing consent (Darya chose A: an office replies).
- No Arabic page now (Arabic is off until after the launch, D94). The page type supports
  translation like every other page.

## Anti-goals
- No third-party QR or share service (the page must load in mainland China). No social
  share widgets that load scripts from outside.
- Nothing invented: the process steps describe what TIC does on every service page today.

## Approaches
1. **Wagtail page type `ClientAreaPage`, seeded** (picked by Darya). Editors change the text
   and the steps in the admin. The Arabic page can use it later. This is how all the other
   TIC pages work.
2. Fixed Django view and template. Faster to build, but every text change needs a developer
   and a deploy. Not picked.

## Decided
- **Page type** `ClientAreaPage` (app `pages`), child of the HomePage, one per locale,
  slug `client-area`. Fields: intro; share heading and text; reach-us heading and text;
  process heading and steps (a list of title + text, editable); request heading, text and
  button label. Seeded from `seed/en.yaml` by `seed_site`.
- **Form (Darya: option A, plus the country field).** A request that an office answers.
  Fields: name (required), email (required), company (optional), phone (optional),
  country (required; it routes the request to the office for that country, like the quote
  form). It uses the core request inbox with its routing and hCaptcha. A new question set
  `callback` in `seed/requests.yaml` holds the country question.
- **Share block**, first on a phone, at the top of the side column on a wide screen:
  - a QR code of the page's public URL, made on our server as SVG (Python `segno`, a new
    small dependency; no outside service);
  - the URL as text, a "Copy link" button and a "Share" button (the phone's own share sheet,
    `navigator.share`); a WhatsApp link (`wa.me/?text=`) and an email link (`mailto:`);
  - one small plain-JS module for Copy and Share. Without JavaScript the QR, the URL and
    the WhatsApp and email links still work.
- **Reach us**: the offices grouped by country, each a link to its office page, head office
  first (the same live offices the Contact page lists). A link to the Contact page.
- **Process**: the steps every service follows, numbered, seeded as:
  1. Send a request; 2. We reply within one working day with the scope and a quote;
  3. We inspect, test or audit; 4. You get the report or the certificate;
  5. Anyone can check the certificate on Verify.
  Each step links where it can (step 1 to the form, step 5 to Verify).
- **Sections**: a short list of links to Services, Industries, Programs, Verify, Offices,
  Contact.

## Constraints
- D53: a cached page cannot carry the form's signed start time, so the form opens on the
  core request page (one click from the button), like the Contact page.
- No inline styles, no utility classes; semantic classes in `static/css/site.css`.
- Square corners, red under 10 % of the page. The QR is black on white.
- Staging mail goes to the test address only (D61).

## Left to the builder
- The exact layout of the side column on wide screens, from the design drop's patterns.
- Test names and the decision number (next free: D97), the ticket row (T53).
