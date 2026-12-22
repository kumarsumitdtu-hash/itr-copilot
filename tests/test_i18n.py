import ast
import re
from pathlib import Path

from itr_copilot.i18n import HI, placeholders, tr

APP = Path(__file__).resolve().parent.parent / "app.py"


def _literals_passed_to_t():
    """Every string literal given to t(...) in app.py (first argument, constants and joined constants)."""
    tree = ast.parse(APP.read_text(encoding="utf-8"))
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "t" and node.args:
            arg = node.args[0]
            try:
                val = ast.literal_eval(arg)
            except (ValueError, SyntaxError):
                continue  # dynamic text such as t(f"{x} regime"): covered by the explicit lists below
            if isinstance(val, str):
                out.append(val)
    return out


def test_every_literal_in_t_calls_has_hindi():
    missing = sorted({s for s in _literals_passed_to_t() if s not in HI})
    assert not missing, f"no Hindi for: {missing}"


def test_dynamic_keys_have_hindi():
    import importlib.util  # noqa: F401
    src = APP.read_text(encoding="utf-8")
    pages = re.search(r"PAGES = \{(.*?)\n\}", src, re.S).group(1)
    titles = re.findall(r'\("([^"]+)", "([^"]+)", ":material', pages)
    assert titles
    for group, title in titles:
        assert group in HI and title in HI, (group, title)
    subs = re.search(r"SUBS = \{(.*?)\n\}", src, re.S).group(1)
    for sub in re.findall(r'": "([^"]+)"', subs):
        assert sub in HI, sub
    for k in ("old regime", "new regime", "Old regime", "New regime"):
        assert k in HI
    for k in ("Gross salary", "HRA exemption", "80C investments", "80D health insurance", "NPS 80CCD(1B)",
              "Professional tax", "TDS deducted", "Taxable income", "Total deductions", "Tax before cess",
              "87A rebate", "Surcharge", "Cess (4%)", "Total tax"):
        assert k in HI, k


def test_placeholders_match_between_english_and_hindi():
    for en, hi in HI.items():
        assert placeholders(en) == placeholders(hi), en


def test_no_empty_translations_and_hindi_script_present():
    for en, hi in HI.items():
        assert hi.strip(), en
        if len(en) > 25:
            assert re.search(r"[\u0900-\u097F]", hi), f"not Hindi: {en}"


def test_tr_falls_back_to_english_and_formats():
    assert tr("Totally untranslated {x}", "hi", x=3) == "Totally untranslated 3"
    assert tr("Age", "en") == "Age" and tr("Age", "hi") == "उम्र"
    assert tr("saves {amt}", "hi", amt="Rs 5") == "Rs 5 की बचत"
    assert tr("saves {amt}", "en", amt="Rs 5") == "saves Rs 5"


def test_telugu_is_a_subset_of_real_app_text_and_covers_navigation():
    from itr_copilot.i18n import LANGUAGES, TE
    assert "te" in LANGUAGES
    for en, te in TE.items():
        assert en in HI, f"Telugu key not an app string: {en}"
        assert placeholders(en) == placeholders(te), en
        assert te.strip() and re.search(r"[\u0C00-\u0C7F]", te) or not any(c.isalpha() for c in te), en
    src = APP.read_text(encoding="utf-8")
    pages = re.search(r"PAGES = \{(.*?)\n\}", src, re.S).group(1)
    for group, title in re.findall(r'\("([^"]+)", "([^"]+)", ":material', pages):
        assert group in TE and title in TE, (group, title)
    subs = re.search(r"SUBS = \{(.*?)\n\}", src, re.S).group(1)
    for sub in re.findall(r'": "([^"]+)"', subs):
        assert sub in TE, sub


def test_untranslated_text_in_telugu_falls_back_to_english_not_hindi():
    assert tr("Monthly SIP", "te") == "Monthly SIP"
    assert tr("Age", "te") == "వయసు" and tr("Age", "hi") == "उम्र"


def test_review_sheet_has_every_string_and_blank_columns():
    import csv
    import io
    from itr_copilot.i18n import review_sheet
    rows = list(csv.reader(io.StringIO(review_sheet("hi"))))
    assert rows[0][2] == "Reviewer's correction" and len(rows) == len(HI) + 1
    assert all(r[2] == "" for r in rows[1:])
