"""A separate voice turn confirms an exact saved-batch snapshot."""

from . import batches, domain
from .guidance import ACKNOWLEDGED, DECLINED, SHARED, GuidanceError, amount, guide
from .models import uid
from .transactions import digest
from .snapshots import snapshot_for


REVIEW_ACTIONS = {
    "share": ("share these terms", "इन शर्तों को साझा करने"),
    "acknowledge": ("acknowledge these terms", "इन शर्तों की पुष्टि करने"),
    "decline": ("decline these terms", "इन शर्तों को अस्वीकार करने"),
}
CANCELLED = guide(
    "Review cancelled. The batch did not change.",
    "समीक्षा रद्द की गई। बैच में कोई बदलाव नहीं हुआ।",
)
STALE = guide(
    "The batch changed. Say no to cancel or give the batch command again to review the latest terms.",
    "बैच बदल गया है। रद्द करने के लिए नहीं भेजें, या नई शर्तें देखने के लिए बैच कमांड दोबारा भेजें।",
)


def eligible_batch(db, actor, batch_id, action, *, lock=False):
    if action == "share":
        batches.worker_only(actor)
    elif actor.role != "contractor":
        raise GuidanceError(
            403,
            "Only the assigned contractor can respond to the shared terms.",
            "सिर्फ़ तय किया गया ठेकेदार साझा शर्तों का जवाब दे सकता है।",
        )
    batch = domain.get_batch(db, actor, batch_id, lock=lock)
    if action == "share" and batch.visibility != "private":
        raise GuidanceError(
            409,
            "This record has already been shared.",
            "यह रिकॉर्ड पहले ही साझा किया जा चुका है।",
        )
    if action != "share" and batch.acknowledgement != "pending":
        raise GuidanceError(
            409,
            "This record is no longer pending contractor review.",
            "इस रिकॉर्ड की ठेकेदार समीक्षा अब बाकी नहीं है।",
        )
    return batch


def response(guidance, **data):
    return {**data, "guidance": guidance, "response_text": guidance["text"]["en"]}


def preview(db, batch, review):
    row = domain.batch_view(db, batch)
    en, hi = REVIEW_ACTIONS[review["action"]]
    issued_en = f"Issued {row['issued_date']}. " if row["issued_date"] else ""
    issued_hi = f"काम मिलने की तारीख {row['issued_date']}। " if row["issued_date"] else ""
    guidance = guide(
        f"Review the exact terms on screen, or choose Read details aloud in private. Send yes or haan to {en}, or no or nahi to cancel.",
        f"स्क्रीन पर शर्तें जाँचें या अकेले में विवरण सुनें दबाएं। {hi} के लिए हाँ भेजें, या रद्द करने के लिए नहीं भेजें।",
        details={
            "en": f"To {en}, review batch {row['id']}, version {row['version']}. {row['quantity']} pieces of {row['item']} at {amount(row['rate_paise'], 'en')} per piece. {issued_en}Due {row['due_date']}. Worker {row['worker']}. Contractor {row['contractor']}. Material notes: {row['material_notes'] or 'none'}. Send yes to confirm or no to cancel.",
            "hi": f"{hi} के लिए बैच {row['id']} का संस्करण {row['version']} जाँचें। काम {row['item']}। {row['quantity']} पीस, प्रति पीस {amount(row['rate_paise'], 'hi')}। {issued_hi}देने की तारीख {row['due_date']}। कामगार {row['worker']}। ठेकेदार {row['contractor']}। सामग्री: {row['material_notes'] or 'कोई नहीं'}। पुष्टि के लिए हाँ या रद्द करने के लिए नहीं भेजें।",
        },
    )
    return response(
        guidance, batch=row, review={"id": review["id"], "guidance": guidance}
    )


def propose(db, actor, context, batch_id, action):
    batch = eligible_batch(db, actor, batch_id, action)
    context.batch_review = {
        "id": uid(),
        "batch_id": batch.id,
        "version": batch.version,
        "snapshot_hash": digest(snapshot_for(batch)),
        "action": action,
    }
    return preview(db, batch, context.batch_review)


def exact_batch(db, actor, review, *, lock=False):
    batch = eligible_batch(db, actor, review["batch_id"], review["action"], lock=lock)
    if review["version"] != batch.version or review["snapshot_hash"] != digest(
        snapshot_for(batch)
    ):
        raise GuidanceError(409, STALE["text"]["en"], STALE["text"]["hi"])
    return batch


def recover(db, actor, review):
    try:
        return preview(db, exact_batch(db, actor, review), review)
    except GuidanceError:
        return response(STALE, review={"id": review["id"], "guidance": STALE})


def decide(db, actor, context, review_id, decision, request_id):
    review = context.batch_review
    if not review or review_id != review["id"]:
        raise GuidanceError(
            409,
            "Review the current batch terms before confirming.",
            "पुष्टि से पहले मौजूदा बैच की शर्तें जाँचें।",
        )
    if decision != "yes":
        context.batch_review = None
        return response(CANCELLED, review=None)
    batch = exact_batch(db, actor, review, lock=True)
    if review["action"] == "share":
        row = batches.share_batch(db, actor, batch.id, review["version"], request_id)
        guidance = SHARED
    else:
        acknowledged = review["action"] == "acknowledge"
        row = batches.acknowledge(
            db,
            actor,
            batch.id,
            review["version"],
            review["snapshot_hash"],
            "acknowledged" if acknowledged else "declined",
            request_id,
        )
        guidance = ACKNOWLEDGED if acknowledged else DECLINED
    context.batch_review = None
    return response(guidance, batch=row, review=None)
