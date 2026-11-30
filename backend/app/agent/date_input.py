"""Dates as they appear in English, Hindi and Hinglish dictation."""

import re
from datetime import date


DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
MONTHS = {
    alias: number
    for number, group in enumerate(
        (
            "january jan जनवरी",
            "february feb फरवरी फ़रवरी",
            "march mar मार्च",
            "april apr अप्रैल",
            "may मई",
            "june jun जून",
            "july jul जुलाई",
            "august aug अगस्त",
            "september sept sep सितंबर सितम्बर",
            "october oct अक्टूबर अक्तूबर",
            "november nov नवंबर नवम्बर",
            "december dec दिसंबर दिसम्बर",
        ),
        1,
    )
    for alias in group.split()
}

HINDI_DAYS = (
    "एक ek",
    "दो do",
    "तीन teen tin",
    "चार char chaar",
    "पाँच पांच panch paanch",
    "छह छः chhah chhe",
    "सात sat saat",
    "आठ ath aath",
    "नौ nau",
    "दस das dus",
    "ग्यारह gyarah",
    "बारह barah",
    "तेरह terah",
    "चौदह chaudah",
    "पंद्रह पन्द्रह pandrah",
    "सोलह solah",
    "सत्रह satrah",
    "अठारह atharah",
    "उन्नीस unnis unnees",
    "बीस bees bis",
    "इक्कीस इकीस ikkis ikis ikkees",
    "बाईस बाइस bais baees",
    "तेईस तेइस teis teiis",
    "चौबीस chaubis chaubees",
    "पच्चीस pachis pachees pachchis",
    "छब्बीस chhabbis",
    "सत्ताईस सत्ताइस sattais sattaees",
    "अट्ठाईस अट्ठाइस atthais",
    "उनतीस untis",
    "तीस tees tis",
    "इकतीस iktis iktees",
)
DAYS = {
    alias: number
    for number, group in enumerate(HINDI_DAYS, 1)
    for alias in group.split()
}
DAYS.update(
    (word, number)
    for number, word in enumerate(
        (
            "first",
            "second",
            "third",
            "fourth",
            "fifth",
            "sixth",
            "seventh",
            "eighth",
            "ninth",
            "tenth",
            "eleventh",
            "twelfth",
            "thirteenth",
            "fourteenth",
            "fifteenth",
            "sixteenth",
            "seventeenth",
            "eighteenth",
            "nineteenth",
            "twentieth",
            "twenty first",
            "twenty second",
            "twenty third",
            "twenty fourth",
            "twenty fifth",
            "twenty sixth",
            "twenty seventh",
            "twenty eighth",
            "twenty ninth",
            "thirtieth",
            "thirty first",
        ),
        1,
    )
)
ENGLISH_ONES = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
DAYS.update(
    (word, number)
    for number, word in enumerate(
        (
            *ENGLISH_ONES,
            "ten",
            "eleven",
            "twelve",
            "thirteen",
            "fourteen",
            "fifteen",
            "sixteen",
            "seventeen",
            "eighteen",
            "nineteen",
            "twenty",
            *(f"twenty {word}" for word in ENGLISH_ONES),
            "thirty",
            "thirty one",
        ),
        1,
    )
)


def choices(names):
    return "|".join(map(re.escape, sorted(names, key=len, reverse=True)))


DAY = rf"(?:[0-9]{{1,2}}(?:st|nd|rd|th)?|{choices(DAYS)})"
MONTH = rf"(?:{choices(MONTHS)})"
START = r"(?<![\w\u0900-\u097f.-])"
END = r"(?![\w\u0900-\u097f-])"
ISO = re.compile(rf"{START}[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}{END}")
NAMED = (
    re.compile(
        rf"{START}(?P<day>{DAY})\s+(?:of\s+)?(?P<month>{MONTH})\.?[,]?\s+(?P<year>[0-9]{{4}}){END}"
    ),
    re.compile(
        rf"{START}(?P<month>{MONTH})\.?\s+(?P<day>{DAY})[,]?\s+(?P<year>[0-9]{{4}}){END}"
    ),
)
PARTIAL = re.compile(
    rf"(?:{DAY}\s+(?:of\s+)?{MONTH}|{MONTH}\.?\s+{DAY})(?:\s+(?:tak|तक))?"
)


class CalendarDateError(ValueError):
    pass


def calendar_date(text):
    text = " ".join(text.casefold().translate(DIGITS).split())
    # Hyphens in English ordinals are equivalent to spaces; keep ISO intact.
    text = re.sub(r"(?<=[a-z])-(?=[a-z])", " ", text)
    results = {date.fromisoformat(match[0]) for match in ISO.finditer(text)}
    for pattern in NAMED:
        for match in pattern.finditer(text):
            day = match["day"]
            number = int(re.match(r"[0-9]+", day)[0]) if day[0].isdigit() else DAYS[day]
            results.add(date(int(match["year"]), MONTHS[match["month"]], number))
    if len(results) > 1:
        raise CalendarDateError("more than one date")
    return next(iter(results), None)


def date_without_year(text):
    text = " ".join(text.casefold().translate(DIGITS).strip(" .!?।").split())
    return bool(PARTIAL.fullmatch(text))
