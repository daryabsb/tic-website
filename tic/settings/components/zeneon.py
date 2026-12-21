"""TIC's configuration of the CMS core: labels, request intake, SEO, analytics, admin
skin.

Keys and defaults: zeneon_cms/conf.py in daryabsb/zeneon-cms. Master plan 02 and 07.
"""

from django.utils.translation import gettext_lazy as _

from tic.settings.components import config

# The spam check is hCaptcha, not Cloudflare Turnstile: exporter pages must load from
# mainland China (D8, D33). Development and tests use hCaptcha's always-pass test keys;
# production and staging read keys from .env.
HCAPTCHA_TEST_SITE_KEY = "10000000-ffff-ffff-ffff-000000000001"
HCAPTCHA_TEST_SECRET_KEY = "0x0000000000000000000000000000000000000000"  # noqa: S105 - public test key

ZENEON_CMS = {
    "contact": {
        # Where a request goes when no routing rule matches. Staging sets it to the test
        # address, never a TIC mailbox (D61).
        "recipient_fallback": config("CONTACT_RECIPIENT", default="info@ticqc.com"),
        "spam_provider": "hcaptcha",
        "hcaptcha_site_key": config("HCAPTCHA_SITE_KEY", default=HCAPTCHA_TEST_SITE_KEY),
        "hcaptcha_secret_key": config("HCAPTCHA_SECRET_KEY", default=HCAPTCHA_TEST_SECRET_KEY),
    },
    # Request intake (master plan 07). Codes "TIC-2026-0001". Country and service group
    # are the structured answers routing acts on (#15, #17).
    "requests": {
        "code_prefix": "TIC",
        # Step 1 offers TIC's service groups and services; rules can match the group
        # (apps/services/intake.py, D41).
        "topic_pages": "apps.services.intake.topic_pages",
        "routing_facts": "apps.services.intake.routing_facts",
        # Head office: a number typed without + or 00 gets +971 in wa.me and tel: links.
        # Per-office codes come with the routing work (#17).
        "default_country_code": "971",
        "required_fields": ["name", "email"],
        # JavaScript off: the request still goes through, flagged "sent without
        # JavaScript" (no human check ran; the server measured the fill time). D42.
        "accept_without_js": True,
        "contact_prefs": [
            ("whatsapp", _("WhatsApp")),
            ("phone", _("Phone call")),
            ("email", _("Email")),
        ],
        "alert_from_email": config("REQUESTS_FROM_EMAIL", default=""),
        "client_reply_to": config("REPLY_TO_EMAIL", default=""),
        # Retention (T70, D116; `purge_requests`, daily timer). Applications with a CV
        # (the Careers page) are kept 6 months (HR, D105). Other requests are kept until
        # the CEO gives the period: REQUEST_RETENTION_MONTHS (empty: kept). Complaints
        # and appeals are quality records: never deleted by the timer (None).
        "retention_months": config(
            "REQUEST_RETENTION_MONTHS", default=None, cast=lambda v: int(v) if v else None
        ),
        "retention_months_by_page_type": {
            "careers.CareersPage": 6,
            "trust.ComplaintsPage": None,
        },
        # The request form's privacy line links the Privacy page while it is live.
        "privacy_path": "about/privacy/",
    },
    # Email only for TIC (D11): the Telegram channel is left out.
    "notify": {
        "channels": ["zeneon_cms.notify.channels.EmailChannel"],
        "prefix": config("NOTIFY_PREFIX", default=""),
    },
    # Edge cache: purged URLs use the public host.
    "cache": {
        "purge_base_urls": [config("WAGTAILADMIN_BASE_URL", default="http://localhost:8000")],
    },
    # Wagtail groups created by the core's data migration (master plan 09). The six TIC
    # roles are built on these three plus the per-office groups (#24).
    "security": {
        "groups": {
            "editors": "Content managers",
            "admins": "Site admins",
            "translators": "Translators: ar",
        },
        "translator_languages": ["ar"],
    },
    "seo": {
        "organisation_type": "Organization",
        "logo": "img/logo/tic-logo-512.png",
        "area_served": [
            "United Arab Emirates",
            "Iraq",
            "Egypt",
            "Saudi Arabia",
            "Jordan",
            "India",
            "China",
            "Pakistan",
            "Sri Lanka",
            "Thailand",
            "Malaysia",
            "Brazil",
            "Botswana",
            "Libya",
        ],
        "address_country": "AE",
        "og_locales": {"en": "en_GB", "ar": "ar_AE"},
        "robots_disallow": ["/admin/", "/django-admin/", "/*/request/", "/*/verify/"],
    },
    # Umami, first-party, after consent (master plan 11, D14). The tag appears only once
    # SiteSettings.umami_website_id is set.
    "analytics": {
        "umami_script_url": "/stats/script.js",
        "umami_host_url": "/stats",
        "umami_domains": ["ticqc.com", "www.ticqc.com", "ticqc.ae"],
    },
    # The utility-bar <select> shows the languages' own names (design: English, العربية).
    "i18n": {
        "switcher_labels": {"en": "English", "ar": "العربية"},
    },
    "admin_skin": {
        "logo": "img/logo/tic-logo-primary.png",
        "logo_alt": "TIC Quality Control",
        "favicon": "img/logo/favicon.svg",
        "title": "TIC Quality Control",
        "login_message": "TIC staff sign-in. Each person uses their own account.",
        # Brand: TIC Black and TIC Red (brand book 10, 11).
        "colors": {"primary": "#1E1E1E", "secondary": "#BD2130"},
    },
}

# Certificate verification (master plan 06; T19, apps.verify). Rates per client IP; after
# this many not-found results in a session a check needs the hCaptcha (D8). The import
# report goes to the Quality Manager's address (blank: printed only).
TIC_VERIFY = {
    "rates": ["10/m", "60/h"],
    "misses_before_captcha": 3,
    "report_email": config("VERIFY_REPORT_EMAIL", default=""),
    "lookup_retention_days": 90,
}
