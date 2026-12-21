"""Gaps: "[ ]" placeholders that nobody has filled yet (T68, D112).

A fact the proposal marks "to be confirmed" stays a bracketed placeholder in the seed and
the admin until its owner gives it (nothing invented). The live site does not show it:
the smallest whole unit that holds one is left out (a facts cell, a line, a card, a
question, a paragraph), and a part left with nothing is not drawn.

- ``has_gap(html)``: True when the text holds a placeholder such as "[date]".
- ``hiding(request)``: True when gaps are hidden for this request. ``SITE_HIDE_GAPS``
  (default True) turns it on; a Wagtail preview always shows them, so an editor sees
  what is still open.
- ``strip_gap_blocks(html)``: rich text without the paragraphs, list items and headings
  that hold a placeholder.
- ``without_gaps(text)``: plain text without the comma-separated parts that are only a
  placeholder ("Maharagama, [postal code]" is "Maharagama"), then without the sentences
  that still hold one.

Template tags (``{% load tic %}``): ``gapunit``, ``gapgroup``, ``gapblocks``,
``gap_free``, ``visible_parts``.
"""

import re

from django.conf import settings
from django.utils.html import strip_tags

# A placeholder: a letter or a digit inside square brackets ("[date]", "[2020]"), no tag,
# quote or brace in it. JSON arrays (quotes) and template syntax (braces) are not.
GAP_RE = re.compile(r"\[[^\[\]<>{}\"\n]{0,200}?[^\W_][^\[\]<>{}\"\n]{0,200}?\]")

BLOCK_RE = re.compile(
    r"<(p|li|h[1-6]|blockquote|dt|dd|tr)\b[^>]*>(?:(?!<\1\b).)*?</\1>", re.S | re.I
)
EMPTY_LIST_RE = re.compile(r"<(ul|ol|dl|tbody|table)\b[^>]*>\s*</\1>", re.I)


def has_gap(text) -> bool:
    return bool(text) and GAP_RE.search(str(text)) is not None


def hiding(request=None) -> bool:
    if not getattr(settings, "SITE_HIDE_GAPS", True):
        return False
    return not getattr(request, "is_preview", False)


def strip_gap_blocks(html: str) -> str:
    """Rich text without the blocks that hold a placeholder."""
    html = BLOCK_RE.sub(lambda m: "" if has_gap(m.group(0)) else m.group(0), str(html))
    previous = None
    while previous != html:
        previous, html = html, EMPTY_LIST_RE.sub("", html)
    return html


SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")


def without_gaps(text) -> str:
    lines = []
    for line in str(text or "").splitlines():
        parts = [part for part in line.split(",") if not GAP_RE.fullmatch(part.strip())]
        line = ",".join(parts).strip().strip(",").strip()
        if has_gap(line):
            line = " ".join(s for s in SENTENCE_RE.split(line) if not has_gap(s)).strip()
        if line:
            lines.append(line)
    return "\n".join(lines)


def is_blank(html: str) -> bool:
    """True when the HTML has no text and no picture in it."""
    return not strip_tags(html).strip() and "<img" not in html and "<svg" not in html
