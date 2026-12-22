"""WCAG 2.1 AA contrast (4.5:1 for normal text) for the colour pairs the app's CSS uses."""
import re
from pathlib import Path

APP = (Path(__file__).resolve().parent.parent / "app.py").read_text(encoding="utf-8")


def lum(hex_):
    h = hex_.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def ratio(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


PAIRS = {
    "body text on page": ("#0f172a", "#ffffff"),
    "muted text on white": ("#64748b", "#ffffff"),
    "muted text on sidebar": ("#64748b", "#f8fafc"),
    "slate text on cards": ("#475569", "#ffffff"),
    "slate text on soft panel": ("#475569", "#f8fafc"),
    "brand on white": ("#0f766e", "#ffffff"),
    "brand on mint": ("#0f766e", "#ccfbf1"),
    "white on banner (darkest to lightest stop)": ("#ffffff", "#0f766e"),
    "white on banner start": ("#ffffff", "#115e59"),
    "disclaimer": ("#64748b", "#ffffff"),
    "amber pill": ("#92400e", "#fde68a"),
    "leaves-app badge": ("#92400e", "#fef3c7"),
    "gate pass": ("#0f766e", "#ccfbf1"),
    "gate fail": ("#be123c", "#ffe4e6"),
    "today pill": ("#9f1239", "#fecdd3"),
}


def test_palette_meets_aa():
    bad = {k: round(ratio(*v), 2) for k, v in PAIRS.items() if ratio(*v) < 4.5}
    assert not bad, bad


def test_section_colours_meet_aa():
    block = re.search(r"GROUP_COLORS = \{(.*?)\n\}", APP, re.S).group(1)
    pairs = re.findall(r'"([^"]+)": \("(#\w+)", "(#\w+)"\)', block)
    assert len(pairs) >= 6
    bad = {n: round(ratio(fg, tint), 2) for n, tint, fg in pairs if ratio(fg, tint) < 4.5}
    assert not bad, bad


def test_css_uses_no_known_low_contrast_text_colours():
    css = APP[APP.index("<style>"):APP.index("</style>")]
    for low in ("#94a3b8", "#cbd5e1", "#a1a1aa"):
        assert not re.search(r"(?<![-\w])color:\s*" + low, css), low
    assert ":focus-visible" in css and "prefers-reduced-motion" in css
