from datetime import date
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from .domain import batch_view, get_batch
from .models import Batch, Draft, Event, User, uid
from .schemas import DraftFields
from .transactions import digest
from .snapshots import snapshot_for

REQUIRED = ["contractor_id", "item", "quantity", "rate_paise", "due_date"]
QUESTIONS = {
    "contractor_id": "Which contractor? Choose one in the form or say Aslam.",
    "item": "What work is this? For example: blouse.",
    "quantity": "How many pieces? For example: quantity 25.",
    "rate_paise": "What is the rate per piece? For example: rate 80 rupees.",
    "due_date": "When is it due? Say Friday, tomorrow, or an ISO date such as 2026-12-04.",
}


def worker_only(actor):
    if actor.role != "worker":
        raise HTTPException(
            403, "Workers record batches. Contractors review explicitly shared terms."
        )


def validated_fields(db, actor, raw):
    worker_only(actor)
    try:
        values = DraftFields.model_validate(raw).model_dump(
            mode="json", exclude_none=True
        )
    except ValidationError as exc:
        raise HTTPException(
            422,
            "Use a positive whole quantity, positive integer-paise rate, and valid date.",
        ) from exc
    if values.get("contractor_id"):
        contractor = db.get(User, values["contractor_id"])
        if not contractor or contractor.role != "contractor":
            raise HTTPException(422, "Choose a valid contractor.")
    if values.get("item"):
        values["item"] = values["item"].strip()
        if not values["item"]:
            raise HTTPException(422, "Enter the work type.")
    return values


def get_draft(db, actor, draft_id, version=None):
    draft = db.scalar(select(Draft).where(Draft.id == draft_id).with_for_update())
    if not draft or draft.actor_id != actor.id:
        raise HTTPException(404, "Draft not found.")
    if version is not None and draft.version != version:
        raise HTTPException(
            409, "Draft changed. Review the latest version before confirming."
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

    def rupees(paise):
        return f"{paise // 100:,}" + (f".{paise % 100:02}" if paise % 100 else "")

    readback = f"{fields.get('quantity', '?')} {fields.get('item', 'pieces')}, {rupees(fields.get('rate_paise', 0))} rupees per piece. Total potential {rupees(potential)} rupees. Contractor {contractor}. Due {fields.get('due_date', 'not set')}. Material notes: {fields.get('material_notes') or 'none'}. Terms version 1. {'Share with contractor for review' if fields.get('visibility') == 'shared' else 'Save privately; only you can see it'}. Kya yeh sahi hai? Send haan or nahi separately."
    return {
        "id": draft.id,
        "version": draft.version,
        "status": draft.status,
        "fields": fields,
        "missing": missing,
        "potential_paise": potential,
        "readback": readback,
        "batch_id": draft.batch_id,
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
        raise HTTPException(409, "This draft is closed. Start a new batch.")
    draft.fields = validated_fields(db, actor, {**draft.fields, **patch})
    draft.version += 1
    draft.status = "ready" if all(draft.fields.get(k) for k in REQUIRED) else "editing"
    db.flush()
    return draft


def decide_draft(db, actor, draft_id, version, decision, request_id):
    worker_only(actor)
    draft = get_draft(db, actor, draft_id, version)
    if draft.status in ["committed", "cancelled"]:
        raise HTTPException(409, "This draft is already closed.")
    if decision != "yes":
        draft.status = "cancelled" if decision == "cancel" else "paused"
        draft.version += 1
        return {
            "draft": draft_view(db, draft),
            "response_text": (
                "Cancelled. Nothing saved."
                if decision == "cancel"
                else "Nothing saved. Correct the quantity, rate, date or visibility, then review again."
            ),
        }
    if draft.status != "ready":
        raise HTTPException(409, "Review a complete draft again before confirming.")
    fields = validated_fields(db, actor, draft.fields)
    if any(not fields.get(k) for k in REQUIRED):
        raise HTTPException(422, "Complete all required fields first.")
    if db.get(Batch, fields["batch_id"]):
        raise HTTPException(
            409, "Batch ID already exists. Change the batch ID and review again."
        )
    batch = Batch(
        id=fields["batch_id"],
        worker_id=actor.id,
        contractor_id=fields["contractor_id"],
        item=fields["item"],
        quantity=fields["quantity"],
        rate_paise=fields["rate_paise"],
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
    }


def share_batch(db, actor, batch_id, version, request_id):
    worker_only(actor)
    batch = get_batch(db, actor, batch_id, lock=True)
    if batch.version != version:
        raise HTTPException(409, "Batch changed. Refresh and review the latest record.")
    if batch.visibility != "private":
        raise HTTPException(409, "This version has already been shared.")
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
        raise HTTPException(
            403, "Only the assigned contractor can acknowledge these terms."
        )
    batch = get_batch(db, actor, batch_id, lock=True)
    if (
        batch.version != version
        or digest(snapshot_for(batch)) != snapshot_hash
        or batch.acknowledgement != "pending"
    ):
        raise HTTPException(
            409, "This shared snapshot is no longer pending. Refresh and review again."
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
