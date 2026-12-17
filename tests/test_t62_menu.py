"""T62 (D106): the top menu says "CoC Programs"; the programs page keeps its full title."""

import re

FULL = "Certificate of Conformity (CoC) Programs"


def menu_labels(html: str) -> list[str]:
    nav = html[
        html.index('class="hdr__nav"') : html.index("</nav>", html.index('class="hdr__nav"'))
    ]
    return re.findall(r'<a href="[^"]*"[^>]*>([^<]+)</a>', nav)


def test_the_menu_shows_the_short_name(client, seeded_home):
    html = client.get("/en/").content.decode()
    labels = menu_labels(html)
    assert "CoC Programs" in labels and FULL not in labels
    menu = html[html.index('class="menu"') :]
    assert ">CoC Programs</a>" in menu[: menu.index("</nav>")]  # the phone menu too


def test_the_programs_page_keeps_its_full_title(client, seeded_home):
    html = client.get("/en/programs/").content.decode()
    assert re.search(r"<h1[^>]*>\s*" + re.escape(FULL), html)
