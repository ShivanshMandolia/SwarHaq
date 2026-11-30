"""Scope short answers to the active capture step in the worker's browser."""

import re

from .. import batch_review, domain, evidence
from ..guidance import GuidanceError, guide
from .client_commands import CONDITION, DIGITS
from .intent import PhotoAnswer, Proposal
from .parser import explicit_decision, normalize


NUMBERS = {
    "one": 1, "ek": 1, "एक": 1, "two": 2, "do": 2, "दो": 2,
    "a couple": 2,
    "three": 3, "teen": 3, "तीन": 3, "four": 4, "char": 4, "चार": 4,
    "five": 5, "paanch": 5, "पाँच": 5, "six": 6, "chhe": 6, "छह": 6,
    "seven": 7, "saat": 7, "सात": 7, "eight": 8, "aath": 8, "आठ": 8,
    "nine": 9, "nau": 9, "नौ": 9, "fourth": 4, "chauthe": 4, "चौथा": 4,
    "ninth": 9, "nauve": 9, "नौवां": 9,
}
CONDITIONS = {
    **CONDITION, "daag hain": "stain", "daag hai": "stain", "दाग है": "stain", "दाग हैं": "stain",
    "stained": "stain", "a stain": "stain", "stain hai": "stain", "daag laga hai": "stain", "दाग लगा है": "stain",
    "torn": "tear", "a tear": "tear", "phata": "tear", "फटी": "tear", "hole": "defect",
}
SAVE = {"save photo", "save this photo", "save it privately", "photo save karo", "फ़ोटो सहेजो", "फोटो सहेजो"}
LEAVE = {"cancel photo session", "finish adding photos", "stop adding photos", "फ़ोटो जोड़ना बंद करो"}


def parse(text, stage):
    bare = " ".join(text.casefold().strip(" .!?।").split()).translate(DIGITS)
    if bare in LEAVE:
        return {"finish": True}
    decision = explicit_decision(bare)
    if decision == "cancel":
        return {"finish": True}
    if stage == "review" and (bare in SAVE or decision):
        return {"approve": bare in SAVE or decision == "confirm"}
    if decision:
        return {}  # A photo turn must never approve the batch underneath it.
    if stage in ("count", "label"):
        if stage == "label" and bare in ("skip", "skip label", "unlabelled", "bina label", "बिना लेबल", "छोड़ो"):
            return {"piece": None}
        if stage == "label":
            number = re.sub(r"^(?:this is for|it's for|piece|label|पीस|लेबल)\s+", "", bare)
            number = re.sub(r"^the\s+|\s+(?:piece|blouse|पीस|ब्लाउज़)(?: in (?:the|this) bundle)?$", "", number)
        else:
            number = re.sub(r"^(?:i'd like|i want|i need) to (?:add|take|upload)\s+", "", bare)
            number = re.sub(r"(?:\s+(?:photos?|pictures?|फ़ोटो|फोटो|of these|please|chahiye))+$", "", number)
        normalized = normalize(number)
        value = int(normalized) if re.fullmatch(r"\d{1,7}", normalized) else NUMBERS.get(number)
        if value is not None:
            return {"count" if stage == "count" else "piece": value}
    if stage == "condition":
        condition = re.sub(r"^(?:there is|it has|it is|kapde (?:par|pe)|कपड़े पर)\s+", "", bare)
        if condition in CONDITIONS:
            return {"condition": CONDITIONS[condition]}
    return None


def action(db, actor, turn, values):
    evidence.worker_only(actor)
    step = turn.photo_step
    if not step or not turn.selected_batch or turn.batch_panel != "capture":
        raise GuidanceError(422, "Open Add photos for the batch first.", "पहले बैच में फ़ोटो जोड़ने का विकल्प खोलें।")
    batch = domain.get_batch(db, actor, turn.selected_batch)
    if step.stage == "count" and "count" in values and not 1 <= values["count"] <= 20:
        values = {}
    if step.stage == "label" and values.get("piece") is not None and not 1 <= values["piece"] <= batch.quantity:
        return batch_review.response(guide(
            f"Choose a piece number from 1 to {batch.quantity}, or skip the label.",
            f"1 से {batch.quantity} तक पीस नंबर चुनें, या लेबल छोड़ दें।",
        ))
    if "approve" in values and values["approve"] and turn.voice_input and not turn.heard_review:
        values = {"readback": True}
    if not values:
        instructions = {
            "count": evidence.CAPTURE,
            "source": guide("Take a photo or choose an image file.", "फ़ोटो लें या कोई तस्वीर चुनें।"),
            "label": guide("What is the piece number? You can also skip the label.", "पीस नंबर क्या है? आप लेबल छोड़ भी सकते हैं।"),
            "condition": guide("What do you see? Choose stain, tear, defect or other.", "क्या दिख रहा है? दाग, फटा, खराबी या अन्य में से चुनें।"),
            "review": guide("Review the photo before saving it privately.", "फ़ोटो को निजी रूप से सहेजने से पहले जाँचें।"),
        }
        return batch_review.response(instructions[step.stage])
    return {"client_action": {"type": "photo_step", "batch_id": batch.id, **step.model_dump(), **values}}


def proposal_values(proposal: Proposal | PhotoAnswer, stage):
    if stage == "count" and proposal.photo_count is not None:
        return {"count": proposal.photo_count}
    if stage == "label" and (proposal.piece is not None or proposal.unlabelled):
        return {"piece": None if proposal.unlabelled else proposal.piece}
    if stage == "condition" and proposal.condition:
        return {"condition": proposal.condition}
    return {}
