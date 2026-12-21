"""Hindi for the main screens.

How it works: the English text in the app is the key. `tr(text, lang)` returns the
Hindi version when one exists and the English text otherwise, so an untranslated
string never breaks a page. Text can carry {placeholders}, filled in from kwargs
after the lookup.

Scope, on purpose: navigation, page headers, and the screens most filers use first
(regime and refund, capital gains, SIP, ITR form finder, deadlines, pre-filing
check labels). Explanations produced by the tax engines ("Why this number?", rule
notes, notice text) stay in English for now, and the app says so on screen.

The Hindi below was written by an AI model and is meant for review by a native
speaker before it ships to users. Technical terms people already use in English
(ITR, SIP, TDS, AIS, HRA, NPS, 80C) are kept in English.
"""

from __future__ import annotations

import re

LANGUAGES = {"en": "English", "hi": "हिन्दी"}

HI: dict[str, str] = {
    # --- navigation groups
    "Filing": "रिटर्न भरना",
    "Mutual funds": "म्यूचुअल फंड",
    "Stocks and trading": "शेयर और ट्रेडिंग",
    "After filing": "रिटर्न के बाद",
    "Ask": "पूछें",
    "About": "जानकारी",
    "Privacy and trust": "गोपनीयता और भरोसा",
    "What happens to what you type, in plain words.": "आप जो लिखते हैं उसका क्या होता है, सरल शब्दों में।",
    "Team only": "केवल टीम के लिए",
    # --- page titles
    "Regime and refund": "कर व्यवस्था और रिफंड",
    "Save more tax": "और कर बचाएं",
    "Which ITR form?": "कौन सा ITR फॉर्म?",
    "Deadlines and late fees": "अंतिम तिथि और विलंब शुल्क",
    "Pre-filing check": "फाइल करने से पहले जांच",
    "Capital gains": "पूंजीगत लाभ",
    "Tax by fund type": "फंड के प्रकार के अनुसार कर",
    "MF tax harvesting": "MF टैक्स हार्वेस्टिंग",
    "SIP planner": "SIP प्लानर",
    "Trader tax (F&O, intraday)": "ट्रेडर कर (F&O, इंट्राडे)",
    "Trade charges": "ट्रेड शुल्क",
    "Stocks, RSUs and dividends": "शेयर, RSU और डिविडेंड",
    "Notice help": "नोटिस में मदद",
    "Ask a tax question": "कर से जुड़ा सवाल पूछें",
    "AI quality dashboard": "AI गुणवत्ता डैशबोर्ड",
    "Funnel dashboard": "फ़नल डैशबोर्ड",
    # --- page subtitles
    "Old vs new regime, refund and HRA, in one place.": "पुरानी बनाम नई कर व्यवस्था, रिफंड और HRA, एक ही जगह।",
    "What each unused deduction would save you.": "हर बची हुई कटौती से आप कितना कर बचा सकते हैं।",
    "Answer a few questions; the form is picked for you.": "कुछ सवालों के जवाब दें, आपका फॉर्म अपने आप चुन लिया जाएगा।",
    "What missing the deadline costs, and what you can still do.": "तारीख चूकने पर कितना खर्च आता है, और अब भी क्या किया जा सकता है।",
    "Short- or long-term, and the tax on it.": "अल्पकालिक या दीर्घकालिक, और उस पर कर।",
    "Rules by fund type, purchase date and sale date.": "फंड के प्रकार, खरीद की तारीख और बिक्री की तारीख के अनुसार नियम।",
    "Book losses and tax-free gains before 31 March.": "31 मार्च से पहले नुकसान और कर-मुक्त लाभ बुक करें।",
    "What a monthly SIP could grow to.": "मासिक SIP कितना बढ़ सकता है।",
    "Intraday, F&O and delivery trades, taxed together.": "इंट्राडे, F&O और डिलीवरी ट्रेड, एक साथ कर के साथ।",
    "Everything a trade really costs.": "एक ट्रेड पर असल में कितना खर्च होता है।",
    "Buybacks, bonus and split, US RSUs and dividends.": "बायबैक, बोनस और स्प्लिट, US RSU और डिविडेंड।",
    "Catch mismatches before the tax department does, and see how ready your return is.":
        "कर विभाग से पहले गड़बड़ियां पकड़ें, और देखें कि आपका रिटर्न कितना तैयार है।",
    "What your notice means and what to do next.": "आपके नोटिस का मतलब क्या है और आगे क्या करना है।",
    "Plain-English answers, with the rules they rely on.": "सरल भाषा में जवाब, उन नियमों के साथ जिन पर वे आधारित हैं।",
    "Does the assistant clear the launch bar, and where does it fail.": "क्या असिस्टेंट लॉन्च का मानक पार करता है, और कहां चूकता है।",
    "Where filers drop off (simulated season).": "फाइल करने वाले कहां रुक जाते हैं (सिमुलेटेड सीज़न)।",
    # --- common
    "Old regime": "पुरानी व्यवस्था", "New regime": "नई व्यवस्था",
    "old regime": "पुरानी कर व्यवस्था", "new regime": "नई कर व्यवस्था",
    "Tax": "कर", "You keep": "आपके पास बचेगा",
    "Yes": "हाँ", "None": "कोई नहीं",
    # --- regime and refund page
    "Import from Form 16: paste Part B text to fill the form": "Form 16 से भरें: Part B का टेक्स्ट यहां चिपकाएं",
    "Form 16 Part B text": "Form 16 Part B का टेक्स्ट",
    "Fill from Form 16": "Form 16 से भरें",
    "Gross salary": "कुल वेतन", "HRA exemption": "HRA छूट", "80C investments": "80C निवेश",
    "80D health insurance": "80D स्वास्थ्य बीमा", "NPS 80CCD(1B)": "NPS 80CCD(1B)",
    "Professional tax": "व्यावसायिक कर", "TDS deducted": "काटा गया TDS",
    "Your employer deducted TDS under the <b>{regime}</b>. You can still pick either regime when you file.":
        "आपके नियोक्ता ने <b>{regime}</b> के तहत TDS काटा है। फाइल करते समय आप कोई भी व्यवस्था चुन सकते हैं।",
    "Read from your Form 16. The form below is filled in; check the figures and edit anything that looks wrong.":
        "आपके Form 16 से पढ़ा गया। नीचे का फॉर्म भर दिया गया है; आंकड़े जांचें और गलत लगे तो बदलें।",
    "Gross salary (Rs/yr)": "कुल वेतन (₹ प्रति वर्ष)", "Age": "उम्र",
    "Interest / other income": "ब्याज / अन्य आय",
    "Use the HRA helper below if you don't know it": "पता न हो तो नीचे दिए HRA सहायक का उपयोग करें",
    "80C (EPF, PPF, ELSS...)": "80C (EPF, PPF, ELSS...)",
    "Home loan interest 24(b)": "होम लोन ब्याज 24(b)", "Own NPS 80CCD(1B)": "अपना NPS 80CCD(1B)",
    "Equity LTCG (112A)": "इक्विटी LTCG (112A)",
    "Old regime tax": "पुरानी व्यवस्था में कर", "New regime tax": "नई व्यवस्था में कर",
    "Pick the {regime}": "चुनें: {regime}", "saves {amt}": "{amt} की बचत",
    "Where your tax comes from": "आपका कर कहां से आता है",
    "Tax on salary and other income": "वेतन और अन्य आय पर कर", "Tax on capital gains": "पूंजीगत लाभ पर कर",
    "Surcharge and cess": "अधिभार और उपकर",
    "Your income, {regime}": "आपकी आय, {regime}", "{pct}% tax": "{pct}% कर",
    "You'd need about {amt} more in old-regime deductions for the old regime to break even.":
        "पुरानी व्यवस्था बराबरी पर आने के लिए आपको उसमें लगभग {amt} और कटौती चाहिए।",
    "See the breakdown": "पूरा हिसाब देखें",
    "Taxable income": "कर योग्य आय", "Total deductions": "कुल कटौती", "Tax before cess": "उपकर से पहले कर",
    "87A rebate": "87A छूट", "Surcharge": "अधिभार", "Cess (4%)": "उपकर (4%)", "Total tax": "कुल कर",
    "HRA helper: work out your exemption": "HRA सहायक: अपनी छूट निकालें",
    "Basic + DA (yearly)": "बेसिक + DA (वार्षिक)", "HRA received (yearly)": "मिला HRA (वार्षिक)",
    "Rent paid (yearly)": "दिया गया किराया (वार्षिक)", "Metro city": "मेट्रो शहर",
    "Your HRA exemption is **{amt}** (old regime only). Enter it in the HRA field above.":
        "आपकी HRA छूट **{amt}** है (केवल पुरानी व्यवस्था में)। इसे ऊपर HRA वाले खाने में भरें।",
    "Refund or tax to pay": "रिफंड या चुकाने वाला कर",
    "TDS deducted (from Form 16 / AIS)": "काटा गया TDS (Form 16 / AIS से)",
    "Advance / self-assessment tax paid": "चुकाया गया एडवांस / सेल्फ-असेसमेंट कर",
    "Expected refund under the {regime}: **{amt}**. It's paid after you file and e-verify.":
        "{regime} में अनुमानित रिफंड: **{amt}**। यह फाइल और e-verify करने के बाद मिलता है।",
    "Tax still to pay under the {regime}: **{amt}**. Pay it as self-assessment tax before filing.":
        "{regime} में अभी चुकाना बाकी कर: **{amt}**। फाइल करने से पहले इसे सेल्फ-असेसमेंट कर के रूप में जमा करें।",
    "Your TDS matches your tax exactly.": "आपका TDS आपके कर के बिल्कुल बराबर है।",
    "For next year, tax after TDS is over Rs 10,000, so advance tax applies: ":
        "अगले साल TDS के बाद कर ₹10,000 से ज़्यादा है, इसलिए एडवांस टैक्स लागू होगा: ",
    "Why this number?": "यह संख्या क्यों?",
    "The explanation inside is in English for now.": "अंदर की व्याख्या फ़िलहाल अंग्रेज़ी में है।",
    # --- capital gains page
    "Sold mutual funds or shares? See whether it's short- or long-term and the tax on it.":
        "म्यूचुअल फंड या शेयर बेचे? देखें कि लाभ अल्पकालिक है या दीर्घकालिक, और उस पर कितना कर लगेगा।",
    "What did you sell?": "आपने क्या बेचा?",
    "Equity mutual fund or shares": "इक्विटी म्यूचुअल फंड या शेयर",
    "Debt mutual fund (bought after Mar 2023)": "डेट म्यूचुअल फंड (मार्च 2023 के बाद खरीदा)",
    "Bought on": "खरीद की तारीख", "Sold on": "बिक्री की तारीख",
    "Amount invested": "निवेश की गई राशि", "Amount received on sale": "बिक्री पर मिली राशि",
    "LTCG already booked this year": "इस साल पहले से बुक किया LTCG",
    "Bought": "खरीदा", "Sold": "बेचा", "Long-term": "दीर्घकालिक", "Short-term": "अल्पकालिक",
    "{n} months held": "{n} महीने रखा",
    "Gain": "लाभ", "Type": "प्रकार", "Tax (incl. 4% cess)": "कर (4% उपकर सहित)",
    "Where your sale money goes": "बिक्री की रकम कहां जाती है", "Gain you keep": "आपके पास बचा लाभ",
    "Holding {days} more days would make this long-term: tax would be {later} instead of {now} (both with cess).":
        "{days} दिन और रखने पर यह दीर्घकालिक हो जाएगा: कर {now} की जगह {later} लगेगा (दोनों उपकर सहित)।",
    "You can still book {amt} of long-term equity gains tax-free this year (tax-gain harvesting).":
        "आप इस साल अब भी {amt} तक का दीर्घकालिक इक्विटी लाभ कर-मुक्त बुक कर सकते हैं (टैक्स-गेन हार्वेस्टिंग)।",
    # --- SIP page
    "See what a monthly SIP could grow to. Returns are not guaranteed.":
        "देखें कि मासिक SIP कितना बढ़ सकता है। रिटर्न की कोई गारंटी नहीं है।",
    "Monthly SIP": "मासिक SIP", "Expected yearly return (%)": "अपेक्षित सालाना रिटर्न (%)", "Years": "वर्ष",
    "You invest": "आपका निवेश", "Estimated value": "अनुमानित मूल्य", "Estimated gain": "अनुमानित लाभ",
    "Your SIP over time": "समय के साथ आपका SIP", "What the final value is made of": "अंतिम मूल्य किससे बना है",
    "Growth": "बढ़ोतरी", "Direct vs regular plan": "डायरेक्ट बनाम रेगुलर प्लान",
    "Direct plan expense ratio (%)": "डायरेक्ट प्लान का खर्च अनुपात (%)",
    "Regular plan expense ratio (%)": "रेगुलर प्लान का खर्च अनुपात (%)",
    "Same fund, same SIP: the direct plan ends at **{d}** vs {r} in the regular plan, **{diff} more** ({pct}%).":
        "वही फंड, वही SIP: डायरेक्ट प्लान में **{d}** बनेगा, जबकि रेगुलर में {r}, यानी **{diff} ज़्यादा** ({pct}%)।",
    "An ELSS SIP also counts toward 80C in the old regime (each instalment has a 3-year lock-in). "
    "Equity gains above Rs 1.25 lakh a year are taxed at 12.5% when you sell.":
        "ELSS SIP पुरानी व्यवस्था में 80C में भी गिना जाता है (हर किस्त पर 3 साल का लॉक-इन)। "
        "सालाना ₹1.25 लाख से ऊपर के इक्विटी लाभ पर बेचते समय 12.5% कर लगता है।",
    # --- ITR form finder
    "Answer a few questions to find your form.": "अपना फॉर्म खोजने के लिए कुछ सवालों के जवाब दें।",
    "Total income for the year": "साल की कुल आय", "House properties you own": "आपके पास कितने मकान हैं",
    "Capital gains": "पूंजीगत लाभ",
    "Only long-term equity gains up to Rs 1.25 lakh": "केवल ₹1.25 लाख तक का दीर्घकालिक इक्विटी लाभ",
    "Other gains": "अन्य लाभ",
    "Business or freelance income": "व्यवसाय या फ्रीलांस आय",
    "Yes, presumptive (44AD / 44ADA)": "हाँ, प्रिज़म्प्टिव (44AD / 44ADA)",
    "Yes, regular books": "हाँ, नियमित बही-खाते",
    "Resident in India": "भारत में निवासी", "Foreign assets or income": "विदेशी संपत्ति या आय",
    "Company director or hold unlisted shares": "कंपनी के डायरेक्टर या अनलिस्टेड शेयर हैं",
    "File **{form}**. {why}": "**{form}** फाइल करें। {why}",
    "Due date for AY 2026-27: {date}.": "AY 2026-27 की अंतिम तिथि: {date}।",
    "Reason (in English)": "कारण (अंग्रेज़ी में)",
    # --- deadlines
    "Missed the deadline? See what it costs and what you can still do.":
        "तारीख चूक गई? देखें कि कितना खर्च आएगा और अब भी क्या किया जा सकता है।",
    "Filing date": "फाइल करने की तारीख", "Total income": "कुल आय", "Tax not covered by TDS": "TDS से कवर न हुआ कर",
    "I have business or freelance income": "मेरी व्यवसाय या फ्रीलांस आय है",
    "Late fee (234F)": "विलंब शुल्क (234F)", "Interest (234A)": "ब्याज (234A)",
    "Days left to file": "फाइल करने के बचे दिन",
    "File a belated return by 31 December 2026. {note}": "31 दिसंबर 2026 तक विलंबित रिटर्न फाइल करें। {note}",
    # --- harvest banner
    "You could save about": "आप लगभग इतना बचा सकते हैं",
    "in tax by acting before 31 March {year}. That is {days} days from today. This is an estimate on the lots above, including 4% cess.":
        "कर में, यदि आप 31 मार्च {year} से पहले कदम उठाएं। आज से यह {days} दिन दूर है। यह ऊपर दिए लॉट पर 4% उपकर सहित अनुमान है।",
    # --- sidebar and footer
    "Language": "भाषा",
    "Hindi covers the main screens. Explanations from the tax engine stay in English for now.":
        "हिन्दी मुख्य स्क्रीन पर उपलब्ध है। कर इंजन की व्याख्याएं फ़िलहाल अंग्रेज़ी में रहेंगी।",
    "An estimate to guide you, not tax advice. Rules for FY 2025-26 (AY 2026-27). Check with a CA for notices, NRI status or business income.":
        "यह मार्गदर्शन के लिए अनुमान है, कर सलाह नहीं। नियम FY 2025-26 (AY 2026-27) के हैं। नोटिस, NRI स्थिति या व्यावसायिक आय के लिए CA से पूछें।",
}

_PLACEHOLDER = re.compile(r"\{(\w+)\}")


def tr(text: str, lang: str = "en", **kw) -> str:
    """Translate `text` into `lang` if a translation exists, then fill {placeholders}."""
    out = HI.get(text, text) if lang == "hi" else text
    if kw:
        try:
            out = out.format(**kw)
        except (KeyError, IndexError, ValueError):
            out = text.format(**kw) if lang == "hi" else out
    return out


def placeholders(s: str) -> set[str]:
    return set(_PLACEHOLDER.findall(s))
