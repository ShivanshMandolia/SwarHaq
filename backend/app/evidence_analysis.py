"""Deterministic observations from visible records, without wage side effects."""

from sqlalchemy import select

from . import domain, evidence, settlement
from .batch_review import response
from .guidance import GuidanceError, amount, guide
from .models import Batch, DisputeReview, Event, User, uid
from .piece_labels import CONDITIONS, piece_label
from .transactions import digest


def normalized(value):
    return " ".join(value.casefold().split())


def return_record(db, batch):
    events = domain.batch_events(db, batch)
    confirmed = next(
        (event for event in reversed(events) if event.type == "return_confirmed"), None
    )
    proposal = settlement.pending(db, batch)
    proposal_id = (
        confirmed.payload["proposal_id"]
        if confirmed
        else proposal.id if proposal and proposal.kind == "return" else None
    )
    proposed = next(
        (
            event
            for event in reversed(events)
            if event.type == "return_proposed"
            and event.payload["proposal_id"] == proposal_id
        ),
        None,
    )
    return proposed, confirmed


def discrepancies(batch, photos, proposed):
    if not proposed:
        return []
    result = []
    prior_labels = proposed.payload.get("evidence_at_return")
    for item in proposed.payload.get("findings", []):
        if (
            item["outcome"] not in ("rejected", "disputed")
            or item["condition"] == "other"
        ):
            continue
        matches = [
            photo
            for photo in photos
            if photo.piece_no == item["piece"]
            and photo.condition == item["condition"]
            and photo.labelled_at
            and (
                prior_labels.get(photo.id) == photo.labelled_at.isoformat()
                if prior_labels is not None
                else photo.recorded_at < proposed.created_at and photo.labelled_at < proposed.created_at
            )
        ]
        if matches:
            result.append(
                {
                    "piece": item["piece"],
                    "label": piece_label(batch.id, item["piece"]),
                    "condition": item["condition"],
                    "outcome": item["outcome"],
                    "evidence_ids": [photo.id for photo in matches],
                    "return_id": proposed.payload["proposal_id"],
                }
            )
    return sorted(result, key=lambda item: item["piece"])


def rejection_reasons(payload):
    if not payload.get("rejected"):
        return set()
    reasons = {
        item["condition"]
        for item in payload.get("findings", [])
        if item["outcome"] == "rejected" and item["condition"] != "other"
    }
    note = normalized(payload.get("reason", ""))
    if note:
        canonical = next(
            (
                key
                for key, labels in CONDITIONS.items()
                if note in (key, f"{key}s", normalized(labels[1]))
            ),
            note,
        )
        reasons.add(canonical)
    return reasons


def comparison(db, batch, proposed):
    if batch.visibility != "shared" or batch.acknowledgement != "acknowledged":
        return {"rates": [], "patterns": []}
    previous = [
        other
        for other in db.scalars(
            select(Batch)
            .where(
                Batch.id != batch.id,
                Batch.worker_id == batch.worker_id,
                Batch.contractor_id == batch.contractor_id,
                Batch.acknowledgement == "acknowledged",
                Batch.visibility == "shared",
                Batch.created_at < batch.created_at,
                Batch.is_demo.is_(False),
            )
            .order_by(Batch.created_at.desc(), Batch.id)
        )
        if normalized(other.item) == normalized(batch.item)
    ][:10]
    rates = [
        {"batch_id": other.id, "rate_paise": other.rate_paise} for other in previous
    ]
    patterns = []
    if proposed and len(previous) >= 3:
        source_ids = [other.id for other in previous]
        historical = list(
            db.scalars(
                select(Event).where(
                    Event.batch_id.in_(source_ids),
                    Event.type == "return_confirmed",
                    Event.created_at < proposed.created_at,
                )
            )
        )
        for reason in sorted(rejection_reasons(proposed.payload)):
            sources = sorted(
                {
                    event.batch_id
                    for event in historical
                    if reason in rejection_reasons(event.payload)
                }
            )
            if len(sources) >= 3:
                patterns.append({"reason": reason, "prior_batches": sources})
    return {"rates": rates, "patterns": patterns}


def data(db, actor, batch_id):
    batch = domain.get_batch(db, actor, batch_id)
    photos = evidence.visible(db, actor, batch)
    proposed, confirmed = return_record(db, batch)
    events = domain.batch_events(db, batch)
    photo_lookup = {photo.id: photo for photo in photos}
    photo_details = {
        photo.id: {"uploader": db.get(User, photo.uploader_id).name, "shared_at": None, "acknowledged_at": None}
        for photo in photos
    }
    for event in events:
        history_key = {"evidence_share": "shared_at", "evidence_share_group": "shared_at",
                       "evidence_acknowledge": "acknowledged_at"}.get(event.type)
        if history_key:
            for snapshot in evidence.history_snapshots(event, photo_lookup, "contractor"):
                photo_details[snapshot["id"]][history_key] = evidence.iso(event.created_at)
    flags = discrepancies(batch, photos, proposed)
    return_sources = {event.payload["proposal_id"]: event for event in events if event.type == "return_proposed"}
    drafts = []
    if actor.role == "worker":
        drafts = [
            {"id": row.id, "created_at": evidence.iso(row.created_at), **row.snapshot}
            for row in db.scalars(
                select(DisputeReview)
                .where(
                    DisputeReview.batch_id == batch.id,
                    DisputeReview.worker_id == actor.id,
                )
                .order_by(DisputeReview.created_at.desc())
            )
        ]
    return {
        "batch_id": batch.id,
        "evidence": [evidence.view(row) for row in photos],
        "photo_details": photo_details,
        "discrepancies": flags,
        "return_sources": {
            key: {"at": evidence.iso(event.created_at), "reason": event.payload.get("reason") or "",
                  "piece_paise": event.payload.get("rate_paise", batch.rate_paise)}
            for key in {flag["return_id"] for flag in [*flags, *(flag for draft in drafts for flag in draft["flags"])]}
            if (event := return_sources.get(key))
        },
        "return_status": "confirmed" if confirmed else "pending" if proposed else None,
        "current_rate_paise": batch.rate_paise,
        "review_drafts": drafts,
        **comparison(db, batch, proposed),
    }


def guidance(result):
    discrepancies = result["discrepancies"]
    count = len(discrepancies)
    summary = (
        (
            "Possible differences were found. Review the earlier photos and return entries on screen.",
            "कुछ संभावित अंतर मिले। स्क्रीन पर पहले की फ़ोटो और वापसी के रिकॉर्ड देखें।",
        )
        if count
        else (
            "No matching earlier observation was found for the labelled return findings you can see.",
            "आपको दिख रहे वापसी के लेबलों के लिए पहले का कोई मिलता-जुलता रिकॉर्ड नहीं मिला।",
        )
    )
    return guide(
        *summary,
        details={
            "en": " ".join(
                f"{item['label']}: {CONDITIONS[item['condition']][0]} was recorded earlier."
                for item in discrepancies
            )
            + f" Current rate: {amount(result['current_rate_paise'], 'en')} per piece. "
            + f"{len(result['patterns'])} repeated-reason observations.",
            "hi": " ".join(
                f"{item['label']} में {CONDITIONS[item['condition']][1]} पहले दर्ज था।"
                for item in discrepancies
            )
            + f" वर्तमान दर {amount(result['current_rate_paise'], 'hi')} प्रति पीस। "
            + f"{len(result['patterns'])} कारण पुराने रिकॉर्ड में बार-बार दिखे।",
        },
    )


def exact_snapshot(db, actor, batch_id, piece):
    evidence.worker_only(actor)
    result = data(db, actor, batch_id)
    flags = [
        flag
        for flag in result["discrepancies"]
        if piece is None or flag["piece"] == piece
    ]
    if not flags:
        raise GuidanceError(
            409,
            "Open a matching discrepancy before creating a private review draft.",
            "निजी समीक्षा मसौदा बनाने से पहले मिलता-जुलता अंतर खोलें।",
        )
    photo_ids = {photo_id for flag in flags for photo_id in flag["evidence_ids"]}
    return {
        "flags": flags,
        "return_status": result["return_status"],
        "observations": [
            item for item in result["evidence"] if item["id"] in photo_ids
        ],
    }


def preview(db, actor, review):
    batch = domain.get_batch(db, actor, review["batch_id"])
    prompt = guide(
        "Would you like to save this private review draft?",
        "क्या आप यह निजी समीक्षा मसौदा सहेजना चाहते हैं?",
        details={
            "en": f"Review draft for {len(review['snapshot']['flags'])} flagged piece labels. Only you can open it.",
            "hi": f"{len(review['snapshot']['flags'])} पीस लेबल के लिए समीक्षा मसौदा। इसे सिर्फ़ आप खोल सकते हैं।",
        },
    )
    return response(
        prompt,
        batch=domain.batch_view(db, batch),
        panel="discrepancies",
        review={"id": review["id"], "guidance": prompt},
    )


def prepare(db, actor, context, batch_id, piece=None):
    batch = domain.get_batch(db, actor, batch_id, lock=True)
    snapshot = exact_snapshot(db, actor, batch.id, piece)
    context.batch_review = {
        "module": "review_draft",
        "id": uid(),
        "batch_id": batch.id,
        "piece": piece,
        "version": batch.version,
        "snapshot": snapshot,
        "hash": digest(snapshot),
    }
    return preview(db, actor, context.batch_review)


def recover(db, actor, review):
    return preview(db, actor, review)


def decide(db, actor, context, review_id, decision, request_id):
    review = context.batch_review
    if review_id != review["id"]:
        evidence.fail(409, evidence.STALE)
    context.batch_review = None
    if decision != "yes":
        return response(
            guide("Draft review closed.", "मसौदे की समीक्षा बंद हुई।"), review=None
        )
    batch = domain.get_batch(db, actor, review["batch_id"], lock=True)
    current = exact_snapshot(db, actor, batch.id, review["piece"])
    if batch.version != review["version"] or digest(current) != review["hash"]:
        evidence.fail(409, evidence.STALE)
    draft = db.scalar(
        select(DisputeReview).where(
            DisputeReview.batch_id == batch.id,
            DisputeReview.snapshot_hash == review["hash"],
        )
    )
    if not draft:
        draft = DisputeReview(
            id=uid(),
            batch_id=batch.id,
            worker_id=actor.id,
            snapshot_hash=review["hash"],
            snapshot=current,
        )
        db.add(draft)
        evidence.append(
            db,
            actor,
            batch,
            "private_review_drafted",
            request_id,
            {"draft_id": draft.id},
        )
    return response(
        guide(
            "Private review draft available in Evidence.",
            "निजी समीक्षा मसौदा साक्ष्य में उपलब्ध है।",
        ),
        batch=domain.batch_view(db, batch),
        panel="discrepancies",
        review=None,
    )
