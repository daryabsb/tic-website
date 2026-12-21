"""Find "[ ]" placeholders on a live site (T68, D112). The launch-day check.

Opens every English page of the sitemap, the request form and two searches, and prints
each bracket it finds: in the text, the head, the attributes and the JSON-LD. Exit 1 when
it finds one. Python 3 standard library only, so it runs on the VM as it is:

    ssh stms-data 'python3 - staging.ticqc.ae ~/tic/staging/basic-auth.txt' < scripts/gap_check.py
    ssh stms-data 'python3 - ticqc.com' < scripts/gap_check.py

A full address (``http://127.0.0.1:8010``) also works, for a test server.
The second argument is the basic-auth file (lines "user: …" and "password: …"); staging
needs it, production does not. ``find_gaps(html)`` is also used by
``tests/test_t68_gaps.py``; it does not use the site's own rule (``apps.pages.gaps``),
so it also finds what that rule misses.
"""

import base64
import json
import re
import sys
import urllib.request

SCRIPT_RE = re.compile(r"<script\b([^>]*)>(.*?)</script>", re.S | re.I)
# Any square brackets with a letter or a digit in them, outside a script.
BRACKET_RE = re.compile(r"\[[^\[\]<>]{0,300}?[^\W_][^\[\]<>]{0,300}?\]")
ALLOWED = {"[email protected]"}  # Cloudflare's own text, never ours (T33)
EXTRA_PATHS = ["/en/request/", "/en/request/?topic=7", "/en/search/?q=inspection"]


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def find_gaps(html: str) -> list[str]:
    """Each placeholder in the page, with the text around it."""
    found = []
    for attrs, body in SCRIPT_RE.findall(html):
        if "ld+json" in attrs:
            try:
                data = json.loads(body)
            except ValueError:
                found.append("JSON-LD that does not parse")
                continue
            found += [f"JSON-LD: {s[:160]}" for s in _strings(data) if BRACKET_RE.search(s)]
    rest = SCRIPT_RE.sub(" ", html)
    for match in BRACKET_RE.finditer(rest):
        if match.group(0) in ALLOWED:
            continue
        around = rest[max(0, match.start() - 100) : match.end() + 20]
        found.append(" ".join(around.split()))
    return found


def _opener(auth_file: str):
    headers = {"User-Agent": "tic-gap-check"}
    if auth_file:
        with open(auth_file, encoding="utf-8") as handle:
            text = handle.read()
        user = re.search(r"^user: *(.*)$", text, re.M).group(1).strip()
        password = re.search(r"^password: *(.*)$", text, re.M).group(1).strip()
        token = base64.b64encode(f"{user}:{password}".encode()).decode()
        headers["Authorization"] = f"Basic {token}"

    def get(url: str) -> str:
        request = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310 (https only)
            return response.read().decode("utf-8", "replace")

    return get


def main(host: str, auth_file: str = "") -> int:
    get = _opener(auth_file)
    base = host.rstrip("/") if "://" in host else f"https://{host}"
    sitemap = get(f"{base}/sitemap.xml")
    paths = sorted(
        {re.sub(r"^https?://[^/]+", "", loc) for loc in re.findall(r"<loc>([^<]+)</loc>", sitemap)}
    )
    paths = [p for p in paths if p.startswith("/en/")] + EXTRA_PATHS
    failed = 0
    for path in paths:
        for line in find_gaps(get(base + path)):
            failed += 1
            print(f"{path}: {line}")
    print(f"gap check {host}: {len(paths)} pages, {failed} placeholders")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
