import re

from .. import domain, settlement
from ..batch_review import response
from ..guidance import GuidanceError, guide
from .intent import Proposal
from .parser import normalize


COUNTS = {
    "accepted": r"accepted|accept|approved|sweekar|स्वीकृत",
    "rework": r"rework|dobara|दोबारा",
    "rejected": r"rejected|reject|अस्वीकृत",
    "disputed": r"disputed|dispute|vivad|विवादित",
}
PREFIXES = {
    "review": r"review (?:return|payment)|(?:wapasi|payment) dekho|वापसी जाँचें|भुगतान जाँचें",
    "return": r"return|wapasi|वापसी",
    "payment": r"payment|pay|bhugtan|भुगतान",
    "settlement": r"balance|outstanding|baaki|बाकी",
    "timeline": r"why this amount(?: for)?|why|timeline|hisaab kyu|हिसाब क्यों",
    "receipt": r"receipt|rasid|रसीद",
}

FINDING_OUTCOMES = {
    "rejected": "rejected",
    "अस्वीकृत": "rejected",
    "disputed": "disputed",
    "विवादित": "disputed",
    "rework": "rework",
    "दोबारा": "rework",
}
FINDING_CONDITIONS = {
    "stain": "stain",
    "stains": "stain",
    "daag": "stain",
    "दाग": "stain",
    "tear": "tear",
    "फटा": "tear",
    "defect": "defect",
    "खराबी": "defect",
    "other": "other",
    "अन्य": "other",
}


def extract_findings(data):
    parts = data.split(";")
    sections, findings = [], []
    for part in parts:
        part = part.strip()
        if not re.match(r"^(?:pieces?|पीस)\s+", part, re.I):
            sections.append(part)
            continue
        match = re.fullmatch(
            r"(?:pieces?|पीस)\s+([0-9]{1,7}(?:\s*,\s*[0-9]{1,7})*)\s+(\S+)\s+(\S+)",
            part.lower().translate(str.maketrans("०१२३४५६७८९", "0123456789")),
        )
        if (
            not match
            or match[2] not in FINDING_OUTCOMES
            or match[3] not in FINDING_CONDITIONS
        ):
            raise GuidanceError(
                422,
                "Use a piece section like: pieces 04,09 rejected stain.",
                "पीस का विवरण ऐसे दें: पीस 04,09 अस्वीकृत दाग।",
            )
        for number in match[1].split(","):
            findings.append(
                {
                    "piece": int(number),
                    "outcome": FINDING_OUTCOMES[match[2]],
                    "condition": FINDING_CONDITIONS[match[3]],
                }
            )
    return "; ".join(sections), findings


def parse_command(text):
    for action, prefix in PREFIXES.items():
        match = re.match(rf"^(?:{prefix})(?=\s|$)", text.strip(), re.IGNORECASE)
        if match:
            tail = text.strip()[match.end() :].strip(" .!?।")
            if action == "settlement" and not tail:
                return None  # Existing aggregate balance query.
            return {"action": action, "tail": tail, "prefix": match[0].lower()}
    return None


def return_review_command(text, pending, question):
    bare = " ".join(normalize(text).strip(" .!?।").split())
    if bare == "review":
        return Proposal(tool="return_review")
    start = re.fullmatch(
        r"(?:(?:start|open) (?:the )?return review|review the return|(?:mujhe )?review k(?:ar|r)na hai|(?:mujhe )?wapasi review k(?:ar|r)na hai|वापसी की समीक्षा(?: करनी है)?)"
        r"(?:\s+(?:for\s+)?(?:batch\s+)?([a-z][a-z0-9-]{1,31}))?", bare,
    )
    if start:
        return Proposal(tool="return_review", batch_ref=start[1].upper() if start[1] else None)
    if pending.get("tool") != "return_review":
        return None
    if question == "batch" and re.fullmatch(r"(?:[a-z](?=[a-z0-9-]*\d)[a-z0-9-]{1,31})", bare):
        return Proposal(tool="return_review", batch_ref=bare.upper())
    fields = {"accepted": "accepted", "rework_count": "rework", "rejected_count": "rejected", "disputed_count": "disputed"}
    number = re.sub(r"\s+(?:pieces?|पीस)$", "", bare)
    for field, aliases in COUNTS.items():
        if (match := re.fullmatch(rf"(?:{aliases})\s+(\d{{1,7}})", number)) and int(match[1]) <= 1000000:
            return Proposal(tool="return_review", **{field: int(match[1])})
    if question in fields:
        if number in ("zero", "none", "shunya", "शून्य") or number in ("no", "nahi", "नहीं") and question != "accepted":
            number = "0"
        if number in ("one", "two", "three", "four", "five", "ek", "do", "teen", "char", "paanch"):
            number = str(("one", "two", "three", "four", "five", "ek", "do", "teen", "char", "paanch").index(number) % 5 + 1)
        if re.fullmatch(r"\d{1,7}", number) and int(number) <= 1000000:
            return Proposal(tool="return_review", **{fields[question]: int(number)})
    if question in ("rework_instruction", "reason"):
        prefix = r"(?:rework instructions?|rework details?|rework|दोबारा काम)" if question == "rework_instruction" else r"(?:reason|karan|कारण)"
        if match := re.fullmatch(rf"{prefix}\s*[:,-]?\s+(.{{1,500}})", text.strip(), re.I):
            return Proposal(tool="return_review", **{question: match[1]})
    return None


def handle(db, actor, context, command):
    action, tail = command["action"], command["tail"]
    match = re.match(r"^(?:batch\s+)?([A-Za-z][A-Za-z0-9-]{1,31})(?=\s|$)", tail, re.I)
    if not match:
        return response(
            guide(
                "Which batch? Give its ID or choose it on the dashboard.",
                "कौन सा बैच? उसका नंबर बताएं या डैशबोर्ड से चुनें।",
            ),
            _question="batch",
        )
    batch_id = match[1].upper()
    data = tail[match.end() :].strip()
    if action in ("timeline", "settlement", "receipt"):
        row = domain.batch_view(db, domain.get_batch(db, actor, batch_id))
        guidance = (
            settlement.receipt(db, actor, batch_id)["guidance"]
            if action == "receipt"
            else settlement.timeline_guidance(db, actor, row) if action == "timeline"
            else settlement.financial_guidance(row, action)
        )
        return response(guidance, batch=row, panel=action)
    if action == "review":
        prefix = command["prefix"]
        kind = (
            "payment"
            if any(term in prefix for term in ("payment", "भुगतान"))
            else "return"
        )
        return settlement.prepare(db, actor, context, batch_id, action, {}, kind=kind)
    if action == "return":
        data, findings = extract_findings(data)
        parts = re.split(r"\s+(?:reason|karan|कारण)\s+", data, maxsplit=1, flags=re.I)
        reason = parts[1] if len(parts) == 2 else ""
        remaining = normalize(parts[0])
        payload = {"reason": reason, "findings": findings}
        while remaining:
            for key, alias in COUNTS.items():
                match = re.match(
                    rf"(?:{alias})\s+(-?[0-9]{{1,9}})(?=[,;\s]|$)", remaining
                )
                if match and key not in payload:
                    payload[key] = int(match[1])
                    remaining = remaining[match.end() :].lstrip(",; ")
                    break
            else:
                return response(
                    guide(
                        "Use one whole-number count per outcome. Repeat the batch ID and counts.",
                        "हर नतीजे के लिए एक पूरी संख्या दें। बैच नंबर और गिनती फिर बताएं।",
                    )
                )
        if "accepted" not in payload:
            return response(
                guide(
                    "How many pieces were accepted? Repeat the batch ID and outcome counts, for example: return A104 accepted 19 rework 4 disputed 2 reason stains.",
                    "कितने पीस स्वीकृत हुए? बैच नंबर और हर गिनती फिर बताएं। जैसे: वापसी A104 स्वीकृत 19 दोबारा 4 विवादित 2 कारण दाग।",
                ),
                _question="accepted",
            )
        if not reason and any(
            payload.get(key) for key in ("rejected", "rework", "disputed")
        ):
            return response(
                guide(
                    "What is the reason for the exceptions? Repeat the return with the reason after the counts.",
                    "बाकी पीस का कारण क्या है? गिनती के बाद कारण जोड़कर वापसी फिर भेजें।",
                ),
                _question="reason",
            )
    else:
        value = re.fullmatch(
            r"(?:rs\.?\s*|₹\s*)?([0-9]{1,16})(?:\.([0-9]{1,2}))?(?:\s+(?:rupees|rupaye|रुपये))?(?:\s+(?:reference|ref|संदर्भ)\s+(.+))?",
            data.translate(str.maketrans("०१२३४५६७८९", "0123456789")),
            re.I,
        )
        if not value or not value[3]:
            return response(
                guide(
                    "What amount in rupees and what payment reference? Try payment A104 1520 reference CASH-1.",
                    "कितने रुपये और भुगतान का संदर्भ क्या है? जैसे: भुगतान A104 1520 संदर्भ CASH-1।",
                ),
                _question="reference",
            )
        payload = {
            "amount_paise": int(value[1]) * 100 + int((value[2] or "").ljust(2, "0")),
            "reference": value[3],
        }
    return settlement.prepare(db, actor, context, batch_id, action, payload)
