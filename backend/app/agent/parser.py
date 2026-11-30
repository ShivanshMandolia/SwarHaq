"""Bounded, documented commands, not general-language understanding."""

import re
from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from .date_input import CalendarDateError, calendar_date, date_without_year

NUMBERS = {
    "twenty five": "25",
    "twenty-five": "25",
    "pachis": "25",
    "pachees": "25",
    "पच्चीस": "25",
    "eighty": "80",
    "assi": "80",
    "अस्सी": "80",
    "hundred": "100",
    "sau": "100",
    "सौ": "100",
    "ten": "10",
    "dus": "10",
    "दस": "10",
    "nineteen": "19",
    "उन्नीस": "19",
    "बीस": "20",
    "twenty": "20",
    "bees": "20",
}
DAYS = {
    "monday": 0,
    "somvar": 0,
    "सोमवार": 0,
    "tuesday": 1,
    "मंगलवार": 1,
    "wednesday": 2,
    "बुधवार": 2,
    "thursday": 3,
    "गुरुवार": 3,
    "friday": 4,
    "shukravar": 4,
    "शुक्रवार": 4,
    "saturday": 5,
    "शनिवार": 5,
    "sunday": 6,
    "रविवार": 6,
}

NAVIGATION_COMMANDS = {
    "work": (
        "open my work",
        "open issued work",
        "mera kaam kholo",
        "मेरा काम खोलें",
        "मेरा काम खोलो",
    ),
    "money": (
        "open my money",
        "open payments",
        "mera hisaab kholo",
        "मेरा हिसाब खोलें",
        "मेरा हिसाब खोलो",
    ),
    "records": (
        "open my records",
        "mere record kholo",
        "मेरे रिकॉर्ड खोलें",
        "मेरे रिकॉर्ड खोलो",
    ),
    "pending": ("open acknowledgements", "पुष्टि बाकी खोलें", "पुष्टि बाकी खोलो"),
    "workers": ("open workers", "कामगार सूची खोलें", "कामगार सूची खोलो"),
    "help": ("help", "open help", "madad", "मदद"),
    "new": ("open new batch", "new batch form", "naya batch kholo", "नया बैच खोलो"),
    "back": ("back", "go back", "pichhe jao", "पीछे जाओ", "वापस जाओ"),
}


def normalize(text):
    text = text.lower().translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    for word, number in NUMBERS.items():
        text = re.sub(r"(?<!\w)" + re.escape(word) + r"(?!\w)", number, text)
    return text.strip()


def explicit_decision(text):
    bare = " ".join(text.strip().strip(" .!?।").casefold().split())
    # A standalone go-ahead only. The graph still checks the current proposal,
    # its version and readback before applying it.
    if re.fullmatch(r"(?:(?:isko|ise)[, ]+)?(?:kar|kr) ?(?:do|dijiye|deejiye)", bare) or re.fullmatch(
        r"(?:(?:इसको|इसे) )?कर ?(?:दो|दीजिए)", bare,
    ) or bare in ("go ahead", "do it"):
        return "confirm"
    if bare in ("haan", "han", "haanji", "hanji", "haan ji", "ji bilkul", "ji kar dijiye", "kar dijiye", "yes", "yes, go ahead", "हाँ", "हां", "हाँ जी", "जी बिल्कुल", "जी कर दीजिए"):
        return "confirm"
    if bare in ("nahi", "nahin", "no", "नहीं", "नही"):
        return "deny"
    if bare in ("cancel", "radd", "रद्द", "रद्द करो"):
        return "cancel"
    return None


def parse(text, missing=None, today=None):
    original, text = text, normalize(text)
    today = today or datetime.now(ZoneInfo("Asia/Kolkata")).date()
    bare = text.strip(" .!?।")
    decision = explicit_decision(original)
    if decision:
        return {"intent": decision, "fields": {}}
    for section, commands in NAVIGATION_COMMANDS.items():
        if bare in commands:
            return {"intent": "navigate", "section": section, "fields": {}}
    batch_action = re.fullmatch(
        r"(share|acknowledge|decline) batch ([a-z][a-z0-9-]{1,31})", bare
    )
    if batch_action:
        action, batch_id = batch_action.groups()
        return {
            "intent": "review_batch",
            "action": action,
            "batch_ref": batch_id.upper(),
            "fields": {},
        }
    hindi_action = re.fullmatch(
        r"बैच ([a-z][a-z0-9-]{1,31}) (साझा करें|की पुष्टि करें|अस्वीकार करें)", bare
    )
    if hindi_action:
        batch_id, phrase = hindi_action.groups()
        action = {
            "साझा करें": "share",
            "की पुष्टि करें": "acknowledge",
            "अस्वीकार करें": "decline",
        }[phrase]
        return {
            "intent": "review_batch",
            "action": action,
            "batch_ref": batch_id.upper(),
            "fields": {},
        }
    hinglish_action = re.fullmatch(
        r"batch ([a-z][a-z0-9-]{1,31}) (share|confirm|reject) karo", bare
    )
    if hinglish_action:
        batch_id, phrase = hinglish_action.groups()
        action = {"share": "share", "confirm": "acknowledge", "reject": "decline"}[
            phrase
        ]
        return {
            "intent": "review_batch",
            "action": action,
            "batch_ref": batch_id.upper(),
            "fields": {},
        }
    direct_batch = re.fullmatch(
        r"(?:open batch|show batch|बैच खोलो) ([a-z][a-z0-9-]{1,31})", bare
    )
    query = direct_batch or re.search(
        r"\b(show|list|balance|hisaab|dikhao|query|earnings|outstanding)\b|हिसाब|दिखाओ|कमाई",
        text,
    )
    ref = direct_batch or re.search(r"\b([a-z][a-z0-9-]*\d[a-z0-9-]*)\b", text)
    if ref and re.search(r"\bsummary\b|सारांश", text):
        query = True
    if query:
        return {
            "intent": "query",
            "fields": {},
            "batch_ref": ref[1].upper() if ref else None,
            "section": "work" if bare in ("list batches", "show batches") else "money",
        }
    fields = {}
    alias = re.search(r"\b(?:batch\s+)?([ab]\d{3}|w[a-f0-9]{10})\b", text)
    if alias:
        fields["batch_id"] = alias[1].upper()
    for item in [
        "blouse",
        "kurta",
        "shirt",
        "embroidery",
        "ब्लाउज",
        "ब्लाउज़",
        "कुर्ता",
        "कमीज",
        "कढ़ाई",
    ]:
        if item in text:
            fields["item"] = {
                "ब्लाउज": "blouse",
                "ब्लाउज़": "blouse",
                "कुर्ता": "kurta",
                "कमीज": "shirt",
                "कढ़ाई": "embroidery",
            }.get(item, item)
            break
    quantity = re.search(
        r"(?:quantity|qty|pieces|count|मात्रा)\s*(?:to|is|=|:)?\s*(-?\d+(?:\.\d+)?)",
        text,
    ) or re.search(
        r"(?<![\w.-])(-?\d+(?:\.\d+)?)\s*(?:blouses?|kurtas?|shirts?|pieces?|पीस|ब्लाउज़|ब्लाउज|कुर्ता)",
        text,
    )
    rate = re.search(
        r"(?:rate|दर)\s*(?:to|is|=|:)?\s*(-?\d+(?:\.\d+)?)", text
    ) or re.search(
        r"(?<![\w.-])(-?\d+(?:\.\d+)?)\s*(?:rupees?|rupaye|rupee|rs\b|रुपये|रुपए|रुपया)",
        text,
    )
    if not rate:
        rate = re.search(r"(?:₹|rs\.?\s*)(-?\d+(?:\.\d+)?)", text) or re.search(
            r"(?<![\w.-])(-?\d+(?:\.\d+)?)\s*(?:per piece|ek piece|a piece)", text
        )
    if quantity:
        q = Decimal(quantity[1])
        if q != q.to_integral_value():
            return {
                "intent": "invalid",
                "fields": {},
                "error": "Quantity must be a whole number.",
                "error_hi": "पीस की संख्या पूर्ण संख्या में बताएं।",
            }
        fields["quantity"] = int(q)
    if rate:
        r = Decimal(rate[1]) * 100
        if r != r.to_integral_value():
            return {
                "intent": "invalid",
                "fields": {},
                "error": "Rate must have at most two decimal places.",
                "error_hi": "दर में दशमलव के बाद अधिक से अधिक दो अंक दें।",
            }
        fields["rate_paise"] = int(r)
    notes = re.search(r"(?:material notes?|notes?|सामग्री)\s*:\s*(.+)", original, re.I)
    date_text = original[: notes.start()] if notes else original
    normalized_date_text = normalize(date_text) if notes else text
    try:
        deadline = calendar_date(date_text)
    except CalendarDateError:
        return {
            "intent": "invalid",
            "fields": {},
            "error": "Which date is the deadline? Give one date with its day, month and year.",
            "error_hi": "काम किस तारीख तक देना है? दिन, महीना और साल के साथ एक तारीख बताएं।",
        }
    except ValueError:
        return {
            "intent": "invalid",
            "fields": {},
            "error": "That date doesn't exist. Please check the day and month, then say the full date again.",
            "error_hi": "यह तारीख कैलेंडर में नहीं है। दिन और महीना जाँचकर पूरी तारीख फिर से बताएं।",
        }
    if deadline:
        fields["due_date"] = deadline.isoformat()
    elif missing == "due_date" and date_without_year(date_text):
        return {
            "intent": "invalid",
            "fields": {},
            "error": "I heard the day and month. Please repeat the full date with the year, for example 21 June 2027.",
            "error_hi": "दिन और महीना समझ आया। साल के साथ पूरी तारीख फिर से कहें, जैसे इक्कीस जून 2027।",
        }
    elif re.search(r"\b(tomorrow|kal)\b|कल", normalized_date_text):
        fields["due_date"] = str(today + timedelta(days=1))
    elif re.search(r"\btoday\b|आज", normalized_date_text):
        fields["due_date"] = str(today)
    else:
        for name, weekday in DAYS.items():
            if re.search(r"(?<!\w)" + name + r"(?!\w)", normalized_date_text):
                offset = (weekday - today.weekday()) % 7
                if "next " + name in normalized_date_text and offset == 0:
                    offset = 7
                fields["due_date"] = str(today + timedelta(days=offset))
                break
    if re.search(r"\b(private|privately|only me|mere liye|sirf mere)\b|निजी", text):
        fields["visibility"] = "private"
    elif re.search(r"\b(share|shared)\b|साझा", text):
        fields["visibility"] = "shared"
    if notes:
        fields["material_notes"] = notes[1].strip()
    # A bare answer is allowed only against the current missing numeric field.
    if missing in ["quantity", "rate_paise"] and re.fullmatch(r"\d+(?:\.\d+)?", bare):
        number = Decimal(bare) * (100 if missing == "rate_paise" else 1)
        if number != number.to_integral_value():
            return {
                "intent": "invalid",
                "fields": {},
                "error": "Use whole pieces and at most two decimal places for rupees.",
                "error_hi": "पीस की संख्या पूर्ण रखें। रुपये की राशि में दशमलव के बाद अधिक से अधिक दो अंक दें।",
            }
        fields[missing] = int(number)
    intent = (
        "issue"
        if fields
        else (
            "deny"
            if re.match(r"^(nahi|nahin|no|नहीं|नही)(?:\s|[,।.!])", text)
            else "unknown"
        )
    )
    return {"intent": intent, "fields": fields, "normalized": text}
