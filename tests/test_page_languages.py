"""The Hindi, Tamil and Telugu text of the tools page (docs/lang) must cover the same sentences and keep every number."""
import json
import re
from pathlib import Path

import pytest

DOCS = Path(__file__).resolve().parents[1] / "docs"
SCRIPTS = {"hi": "\u0900-\u097f", "ta": "\u0b80-\u0bff", "te": "\u0c00-\u0c7f"}


def words(code):
    text = (DOCS / "lang" / f"{code}.js").read_text(encoding="utf-8")
    body = re.search(r"ITR_I18N\.add\(\"" + code + r"\",(\{.*\})\);\s*$", text, re.S)
    return json.loads(body.group(1))


def numbers(text):
    return sorted(re.findall(r"\d[\d,.]*\d|\d", re.sub(r"\{\w\}", "", text)))


def test_every_language_has_the_same_sentences():
    assert set(words("hi")) == set(words("ta")) == set(words("te"))


@pytest.mark.parametrize("code", SCRIPTS)
def test_numbers_placeholders_and_bold_match_the_english(code):
    for english, text in words(code).items():
        assert numbers(english) == numbers(text), english
        assert sorted(re.findall(r"\{\w\}", english)) == sorted(re.findall(r"\{\w\}", text)), english
        assert english.count("<b>") == text.count("<b>") == text.count("</b>"), english


@pytest.mark.parametrize("code", SCRIPTS)
def test_no_letters_from_another_script(code):
    others = "".join(r for c, r in SCRIPTS.items() if c != code)
    for english, text in words(code).items():
        # the danda (full stop) sits in the Devanagari block and is only used in Hindi
        assert not re.search(f"[{others}]", text), english


def test_the_language_file_has_no_lookbehind():
    """Safari before 16.4 rejects the whole file if it holds one."""
    assert not re.search(r"\(\?<[=!]", (DOCS / "i18n.js").read_text(encoding="utf-8"))
