"""The public page must keep its colours in older browsers.

light-dark(), color-mix() and :has() are dropped by browsers from before 2023-24. When a colour variable
used light-dark(), every colour on the page vanished there and the ITR flowchart turned into black boxes.
"""
import re
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"


def _css():
    html = (DOCS / "index.html").read_text(encoding="utf-8")
    css = "\n".join(re.findall(r"<style>(.*?)</style>", html, re.S)) + (DOCS / "interactive.css").read_text(encoding="utf-8")
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def test_no_recent_only_css():
    assert not re.findall(r"light-dark\(|color-mix\(|:has\(|oklch\(", _css())


def test_every_colour_variable_is_defined():
    css = _css()
    js = "".join((DOCS / f).read_text(encoding="utf-8") for f in ("interactive.js", "visuals.js"))
    defined = set(re.findall(r"(--[\w-]+)\s*:", css)) | set(re.findall(r"setProperty\('(--[\w-]+)'", js))
    used = set(re.findall(r"var\((--[\w-]+)", css + js))
    assert used <= defined, used - defined


def test_each_section_has_its_own_colours():
    css = _css()
    brands = re.findall(r'^\[data-group="([^"]+)"\]\{--brand:(#\w+)', css, re.M)
    assert {g for g, _ in brands} == {"Mutual funds", "Stocks and trading", "After filing"}
    assert len({c for _, c in brands} | {"#0f766e"}) == 4
