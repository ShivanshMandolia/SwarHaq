import re

from .. import domain, evidence, evidence_analysis
from ..batch_review import response
from ..guidance import GuidanceError, guide
from .intent import Proposal


PREFIXES = {
    "capture": r"capture evidence|take photo|upload photo|photo lo|फ़ोटो लें|फोटो लें",
    "label": r"label evidence|correct label|label badlo|लेबल बदलें",
    "share": r"share evidence|evidence share karo|साक्ष्य साझा करें",
    "acknowledge": r"acknowledge evidence|साक्ष्य की पुष्टि करें",
    "draft": r"draft dispute review|private review|निजी समीक्षा",
    "discrepancies": r"discrepancies|discrepancy|rate comparison|rejection patterns|antar dekho|अंतर देखें|दर की तुलना",
    "lookup": r"evidence|show photos|photos dikhao|फ़ोटो दिखाएं|फोटो दिखाएं|साक्ष्य",
}


def parse_command(text):
    text = text.strip(" .!?।").translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    for action, pattern in PREFIXES.items():
        match = re.match(rf"^(?:{pattern})(?=\s|$)", text, re.I)
        if match:
            return {"action": action, "arguments": text[match.end() :].strip()}
    return None


def contextual_command(text):
    bare = " ".join(text.casefold().strip(" .!?।").split())
    named = re.fullmatch(r"(?:yeh?|इन|ये)\s+(?:dono|दोनों)\s+(?:photos?|फ़ोटो|फोटो)\s+(.+?)\s+(?:ko|को)\s+(?:bhi\s+)?(?:dikha (?:do|dijiye)|share (?:karo|kar do)|दिखा दो)", bare)
    if named and len(named[1]) <= 100:
        name = re.sub(r"\s+(?:bhai(?:ya)?|भाई)$", "", named[1])
        return Proposal(tool="evidence_share_group", contractor=name, detected_language="hi")
    both = re.fullmatch(r"share both photos(?:\s+(?:batch\s+)?([a-z][a-z0-9-]{1,31}))?", bare)
    if both:
        return Proposal(tool="evidence_share_group", batch_ref=both[1].upper() if both[1] else None)
    if re.fullmatch(r"(?:which photos (?:did i save|have i saved|i saved)|maine (?:kaun si|kin kin kapdon ki(?: kharab hone ki)?) photos? (?:save ki|rakhi thi))", bare):
        return Proposal(tool="evidence_lookup", detected_language="hi" if bare.startswith("maine") else "en")
    return None


def choose_evidence(db, actor, batch, selector):
    rows = evidence.visible(db, actor, batch)
    if re.fullmatch(r"[0-9]{1,7}", selector):
        number = int(selector)
        found = [row for row in rows if row.piece_no == number]
    else:
        found = [row for row in rows if row.id == selector.lower()]
    if len(found) != 1:
        raise GuidanceError(
            422,
            "Choose one visible photo by ID or select it in the Evidence screen.",
            "आईडी से एक दिख रही फ़ोटो चुनें या साक्ष्य स्क्रीन में उसे चुनें।",
        )
    return found[0]


def handle(db, actor, context, command):
    action = command["action"]
    match = re.fullmatch(
        r"(?:batch\s+)?([A-Za-z][A-Za-z0-9-]{1,31})(?:[/\s]+(.*))?",
        command["arguments"],
        re.I,
    )
    if not match:
        return response(
            guide(
                "Which batch? Give its ID, for example evidence A104.",
                "कौन सा बैच? उसका नंबर बताएं, जैसे साक्ष्य A104।",
            ),
            _question="batch",
        )
    batch = domain.get_batch(db, actor, match[1].upper())
    selector = re.sub(r"^(?:piece|पीस)\s+", "", (match[2] or "").lower())
    row = domain.batch_view(db, batch)
    if action == "capture":
        evidence.worker_only(actor)
        return response(evidence.CAPTURE, batch=row, panel="capture")
    if action == "lookup":
        if selector:
            photo = choose_evidence(db, actor, batch, selector)
            return evidence.lookup(db, batch, [photo], photo=photo)
        return evidence.lookup(db, batch, evidence.visible(db, actor, batch))
    if action == "discrepancies":
        data = evidence_analysis.data(db, actor, batch.id)
        return response(
            evidence_analysis.guidance(data), batch=row, panel="discrepancies"
        )
    if action == "draft":
        if selector and not re.fullmatch(r"[0-9]{1,7}", selector):
            raise GuidanceError(
                422,
                "Give a piece number or open the draft from a flag.",
                "पीस नंबर दें या किसी अंतर से मसौदा खोलें।",
            )
        return evidence_analysis.prepare(
            db, actor, context, batch.id, int(selector) if selector else None
        )
    piece = None
    if action == "label":
        parsed = re.fullmatch(
            r"(\S+)\s+(?:as|to|को)\s+([0-9]{1,7}|unlabelled|बिना-लेबल)", selector
        )
        if not parsed:
            return response(
                guide(
                    "Give the current photo ID or piece and a new label. For example, label evidence A104 09 as 04.",
                    "मौजूदा फ़ोटो आईडी या पीस और नया लेबल बताएं। जैसे, लेबल बदलें A104 09 को 04।",
                ),
                batch=row,
                panel="evidence",
                _question="label",
            )
        selector, target = parsed.groups()
        piece = int(target) if target.isdigit() else None
    photo = choose_evidence(db, actor, batch, selector)
    return evidence.prepare(db, actor, context, batch.id, photo.id, action, piece=piece)
