from datetime import date
from pydantic import ValidationError
from sqlalchemy import select
from .domain import batch_view, get_batch
from .models import Batch, Draft, Event, User, uid
from .schemas import DraftFields
from .transactions import digest
from .snapshots import snapshot_for
from .guidance import GuidanceError, draft_guidance, saved_batch

REQUIRED = ["contractor_id", "item", "quantity", "rate_paise", "due_date"]


def worker_only(actor):
    if actor.role != "worker":
        raise GuidanceError(
            403,
            "Workers record batches. Contractors review explicitly shared terms.",
            "कामगार बैच दर्ज करते हैं। ठेकेदार साझा की गई शर्तों की समीक्षा करते हैं।",
        )


def validated_fields(db, actor, raw):
    worker_only(actor)
    try:
        values = DraftFields.model_validate(raw).model_dump(
            mode="json", exclude_none=True
        )
    except ValidationError as exc:
        raise GuidanceError(
            422,
            "Enter a whole number of pieces above zero, a valid rate and a valid date.",
            "पीस की संख्या शून्य से बड़ी पूर्ण संख्या होनी चाहिए। सही दर और तारीख दर्ज करें।",
        ) from exc
    if values.get("contractor_id"):
        contractor = db.get(User, values["contractor_id"])
        if not contractor or contractor.role != "contractor":
            raise GuidanceError(
                422, "Choose a contractor from the list.", "सूची से ठेकेदार चुनें।"
            )
    if values.get("item"):
        values["item"] = values["item"].strip()
        if not values["item"]:
            raise GuidanceError(422, "Enter the work type.", "काम का प्रकार दर्ज करें।")
    if values.get("issued_date") and values.get("due_date") and values["issued_date"] > values["due_date"]:
        raise GuidanceError(
            422, "When is the work due? The deadline must be on or after the issue date.",
            "काम कब देना है? देने की तारीख काम मिलने की तारीख से पहले नहीं हो सकती।",
        )
    return values


def get_draft(db, actor, draft_id, version=None):
    draft = db.scalar(select(Draft).where(Draft.id == draft_id).with_for_update())
    if not draft or draft.actor_id != actor.id:
        raise GuidanceError(
            404, "Draft not found. Start a new batch.", "मसौदा नहीं मिला। नया बैच शुरू करें।"
        )
    if version is not None and draft.version != version:
        raise GuidanceError(
            409,
            "Draft changed. Reload the current draft and review it before confirming.",
            "मसौदा बदल गया है। पुष्टि से पहले नया मसौदा खोलकर जाँचें।",
        )
    return draft


def draft_view(db, draft):
    fields = draft.fields
    missing = [key for key in REQUIRED if not fields.get(key)]
    contractor = (
        db.get(User, fields["contractor_id"]).name
        if fields.get("contractor_id")
        else "not selected"
    )
    potential = fields.get("quantity", 0) * fields.get("rate_paise", 0)

    guidance = draft_guidance(fields, missing, draft.status, contractor, potential)
    return {
        "id": draft.id,
        "version": draft.version,
        "status": draft.status,
        "fields": fields,
        "missing": missing,
        "potential_paise": potential,
        "readback": (guidance["details"] or guidance["text"])["en"],
        "guidance": guidance,
        "batch_id": draft.batch_id,
    }


def draft_response(view):
    return {
        "draft": view,
        "response_text": view["readback"],
        "guidance": view["guidance"],
    }


def next_alias(db):
    for alias in ["A104", "B205"]:
        if not db.get(Batch, alias):
            return alias
    return "W" + uid().replace("-", "")[:10].upper()


def create_draft(db, actor, raw):
    fields = validated_fields(db, actor, raw)
    fields.setdefault("batch_id", next_alias(db))
    draft = Draft(
        actor_id=actor.id,
        fields=fields,
        status="ready" if all(fields.get(k) for k in REQUIRED) else "editing",
    )
    db.add(draft)
    db.flush()
    return draft


def update_draft(db, actor, draft_id, version, patch):
    draft = get_draft(db, actor, draft_id, version)
    if draft.status in ["committed", "cancelled"]:
        raise GuidanceError(
            409,
            "This draft is closed. Start a new batch.",
            "यह मसौदा बंद है। नया बैच शुरू करें।",
        )
    draft.fields = validated_fields(db, actor, {**draft.fields, **patch})
    draft.version += 1
    draft.status = "ready" if all(draft.fields.get(k) for k in REQUIRED) else "editing"
    db.flush()
    return draft


def decide_draft(db, actor, draft_id, version, decision, request_id):
    worker_only(actor)
    draft = get_draft(db, actor, draft_id, version)
    if draft.status in ["committed", "cancelled"]:
        raise GuidanceError(
            409, "This draft is already closed.", "यह मसौदा पहले ही बंद हो चुका है।"
        )
    if decision != "yes":
        draft.status = "cancelled" if decision == "cancel" else "paused"
        draft.version += 1
        return draft_response(draft_view(db, draft))
    if draft.status != "ready":
        raise GuidanceError(
            409,
            "Complete the draft and review it again before confirming.",
            "पुष्टि से पहले मसौदा पूरा करें और दोबारा जाँचें।",
        )
    fields = validated_fields(db, actor, draft.fields)
    if any(not fields.get(k) for k in REQUIRED):
        raise GuidanceError(
            422, "Complete all required fields first.", "पहले सभी ज़रूरी जानकारी भरें।"
        )
    if db.get(Batch, fields["batch_id"]):
        raise GuidanceError(
            409,
            "Batch ID already exists. Change the batch ID and review again.",
            "यह बैच नंबर पहले से है। बैच नंबर बदलें और मसौदा दोबारा जाँचें।",
        )
    batch = Batch(
        id=fields["batch_id"],
        worker_id=actor.id,
        contractor_id=fields["contractor_id"],
        item=fields["item"],
        quantity=fields["quantity"],
        rate_paise=fields["rate_paise"],
        issued_date=date.fromisoformat(fields["issued_date"]) if fields.get("issued_date") else None,
        due_date=date.fromisoformat(fields["due_date"]),
        material_notes=fields.get("material_notes", ""),
        visibility=fields["visibility"],
        acknowledgement="pending" if fields["visibility"] == "shared" else "not_shared",
    )
    db.add(batch)
    db.flush()
    snapshot = snapshot_for(batch)
    db.add(
        Event(
            batch_id=batch.id,
            actor_id=actor.id,
            type="issue_recorded",
            payload={
                "snapshot": snapshot,
                "snapshot_hash": digest(snapshot),
                "draft_id": draft.id,
                "draft_version": version,
            },
            request_id=digest([actor.id, request_id]),
        )
    )
    draft.status, draft.batch_id = "committed", batch.id
    draft.version += 1
    return {
        "draft": draft_view(db, draft),
        "batch": batch_view(db, batch),
        "response_text": f"Batch {batch.id} saved {'privately' if batch.visibility == 'private' else 'and shared for contractor review'}. Potential value is not earned wages.",
        "guidance": saved_batch(batch.visibility == "shared"),
    }


def share_batch(db, actor, batch_id, version, request_id):
    worker_only(actor)
    batch = get_batch(db, actor, batch_id, lock=True)
    if batch.version != version:
        raise GuidanceError(
            409,
            "Batch changed. Refresh and review the latest record.",
            "बैच बदल गया है। ताज़ा रिकॉर्ड खोलकर जाँचें।",
        )
    if batch.visibility != "private":
        raise GuidanceError(
            409,
            "This version has already been shared.",
            "यह रिकॉर्ड पहले ही साझा किया जा चुका है।",
        )
    batch.visibility, batch.acknowledgement = "shared", "pending"
    batch.version += 1
    snapshot = snapshot_for(batch)
    db.add(
        Event(
            batch_id=batch.id,
            actor_id=actor.id,
            type="issue_shared",
            payload={"snapshot": snapshot, "snapshot_hash": digest(snapshot)},
            request_id=digest([actor.id, request_id]),
        )
    )
    return batch_view(db, batch)


def acknowledge(db, actor, batch_id, version, snapshot_hash, decision, request_id):
    if actor.role != "contractor":
        raise GuidanceError(
            403,
            "Only the assigned contractor can acknowledge these terms.",
            "सिर्फ़ तय किया गया ठेकेदार इन शर्तों की पुष्टि कर सकता है।",
        )
    batch = get_batch(db, actor, batch_id, lock=True)
    if (
        batch.version != version
        or digest(snapshot_for(batch)) != snapshot_hash
        or batch.acknowledgement != "pending"
    ):
        raise GuidanceError(
            409,
            "This shared snapshot is no longer pending. Refresh and review again.",
            "यह साझा रिकॉर्ड अब समीक्षा के लिए बाकी नहीं है। ताज़ा रिकॉर्ड खोलकर जाँचें।",
        )
    db.add(
        Event(
            batch_id=batch.id,
            actor_id=actor.id,
            type=f"issue_{decision}",
            payload={
                "version": version,
                "terms_version": batch.terms_version,
                "snapshot_hash": snapshot_hash,
                "scope": "issue_terms",
            },
            request_id=digest([actor.id, request_id]),
        )
    )
    batch.acknowledgement = decision
    batch.version += 1
    return batch_view(db, batch)
