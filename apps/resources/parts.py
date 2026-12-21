"""A page's Download rows drawn as one of its numbered parts (T69, D115).

``DownloadsPart`` is not a stream block: the rows are the ``Download`` snippets whose
program or service is the page, so an editor keeps every file in one place (the
downloads library) and the page lists it. The object answers what the service page
template, ``visible_parts``, ``toc_of`` and ``{% include_block %}`` ask of a stream
child: ``block_type``, ``value``, ``block.render`` and ``render_as_block``.
"""

from django.template.loader import render_to_string


class DownloadsPart:
    block_type = "downloads"
    template = "services/parts/downloads.html"

    def __init__(self, rows):
        self.value = list(rows)
        self.block = self

    def render(self, value, context=None):
        return render_to_string(self.template, {**(context or {}), "value": value})

    def render_as_block(self, context=None):
        flat = context.flatten() if hasattr(context, "flatten") else dict(context or {})
        return self.render(self.value, flat)
