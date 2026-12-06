"""Staging runs the production settings; Caddy adds basic auth and noindex.

Staging shares prod's Resend key, so every message it sends carries a prefix:
NOTIFY_PREFIX, or "[staging]" when it is blank or missing.
"""

from split_settings.tools import include

from tic.settings.components import config

include("production.py")

# Staging shows English only, like production: nobody reaches Arabic until after the
# launch (Darya, Dec 6, 2026; T47, D91). /ar/ answers 302 to /en/. production.py reads
# SITE_PUBLIC_LANGUAGES (default "en"); set it in the staging .env to show Arabic again.

ZENEON_CMS["notify"]["prefix"] = config("NOTIFY_PREFIX", default="") or "[staging]"  # noqa: F821
