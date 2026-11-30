"""Deterministic UI commands. Client actions cannot approve ledger operations."""

import re

from .. import domain, evidence, settlement
from ..batch_review import response
from ..guidance import guide


CONTROLS = {
    "replay": ("replay", "repeat", "phir sunao", "फिर सुनाओ", "फिर सुनें"),
    "read_details": (
        "read details aloud",
        "read details",
        "details sunao",
        "vivaran sunao",
        "vivran sunao",
        "vivaran sunaiye",
        "विवरण सुनाओ",
        "विवरण सुनें",
    ),
    "camera_close": ("close camera", "cancel photo", "camera band karo", "कैमरा बंद करो"),
}
CAMERA_SHUTTER = (
    r"(?:take|capture|click|snap)\s+(?:(?:a|the)\s+)?(?:photo(?:graph)?|picture|image)"
    r"|(?:photo|tasveer|tasvir)\s+kh(?:ee|i|e)n?ch(?:o|e|he|iye)"
    r"|(?:फ़ोटो|फोटो|तस्वीर)\s+खींच(?:ो|े|ें|िए|िये)"
)
LANGUAGE = {
    "en": ("english", "angrezi", "अंग्रेज़ी", "अंग्रेजी"),
    "hi": ("hindi", "हिंदी", "हिन्दी"),
}
CONDITION = {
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
DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def parse_command(text):
    bare = text.strip(" .!?।").casefold()
    for action, phrases in CONTROLS.items():
        if bare in phrases:
            return {"type": action}
    language = re.fullmatch(
        r"(?:speak|language|switch to|change language to|भाषा) (.+)", bare
    )
    if language:
        for code, names in LANGUAGE.items():
            if language[1] in names:
                return {"type": "language", "language": code}
        return {"type": "language_help"}
    if bare in ("hindi mein samjhao", "hindi mein bolo", "हिंदी में समझाओ", "हिंदी में बोलो"):
        return {"type": "language", "language": "hi"}
    if bare in ("english mein samjhao", "english mein bolo", "अंग्रेज़ी में बोलो"):
        return {"type": "language", "language": "en"}
    shutter = re.fullmatch(
        rf"(?:please\s+)?(?:{CAMERA_SHUTTER})"
        r"(?:\s+(?:batch\s+([a-z][a-z0-9-]{1,31})|([a-z](?=[a-z0-9-]*\d)[a-z0-9-]{1,31})))?"
        r"(?:\s+(?:please|now|na|ना))?", bare
    )
    if shutter:
        batch = shutter[1] or shutter[2]
        return {"type": "camera_capture", "batch_id": batch.upper() if batch else None}
    for action, phrase in (
        ("camera_open", r"open (?:the )?camera|camera kholo|कैमरा खोलो"),
        ("whatsapp_prepare", r"prepare whatsapp|whatsapp receipt|व्हाट्सऐप रसीद"),
    ):
        match = re.fullmatch(
            rf"(?:{phrase})(?:\s+(?:batch\s+)?([a-z][a-z0-9-]{{1,31}}))?", bare
        )
        if match:
            return {"type": action, "batch_id": match[1].upper() if match[1] else None}
    match = re.fullmatch(
        r"(?:save photo|photo save karo|फ़ोटो सहेजो|फोटो सहेजो)(?:\s+(.*))?",
        text.strip().rstrip(".!?।"),
        re.I,
    )
    if match:
        instructions = (match[1] or "").translate(DIGITS)
        details = re.fullmatch(
            r"(?:(?:piece|पीस)\s+([0-9]{1,7})\s+)?(?:condition\s+|हालत\s+)?(\S+)"
            r"(?:\s+(?:notes?|नोट)\s*:\s*(.{1,1000}))?",
            instructions.strip(),
            re.I,
        )
        if details and details[2].casefold() in CONDITION:
            return {
                "type": "photo_save",
                "piece": int(details[1]) if details[1] else None,
                "condition": CONDITION[details[2].casefold()],
                "notes": details[3] or "",
            }
        return {"type": "photo_help"}
    return None


def handle(db, actor, action):
    kind = action["type"]
    if kind == "language_help":
        return response(
            guide(
                "Say language English or language Hindi.", "भाषा हिंदी या भाषा अंग्रेज़ी कहें।"
            )
        )
    if kind == "photo_help":
        evidence.worker_only(actor)
        return response(
            guide(
                "Say save photo piece 04 condition stain. Leave out the piece number for an unlabelled photo.",
                "फ़ोटो सहेजो पीस 04 हालत दाग कहें। बिना लेबल के लिए पीस नंबर छोड़ दें।",
            )
        )
    if kind in ("camera_open", "camera_capture", "camera_close", "photo_save"):
        evidence.worker_only(actor)
    if kind in ("camera_open", "camera_capture", "whatsapp_prepare"):
        batch_id = action["batch_id"]
        if not batch_id:
            return response(
                guide(
                    "Which batch? Say the command again with the batch ID.",
                    "कौन सा बैच? बैच नंबर के साथ कमांड फिर कहें।",
                )
            )
        batch = domain.get_batch(db, actor, batch_id)
        if kind in ("camera_open", "camera_capture"):
            return {
                "batch": domain.batch_view(db, batch),
                "panel": "capture",
                "client_action": action,
            }
        receipt = settlement.receipt(db, actor, batch_id)
        return response(
            receipt["guidance"],
            batch=domain.batch_view(db, batch),
            panel="receipt",
            client_action=action,
        )
    if kind == "language":
        return response(
            guide("English guidance is selected.", "हिंदी मार्गदर्शन चुना गया।"),
            client_action=action,
        )
    return {"client_action": action}
