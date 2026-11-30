"""Authorized photo storage and versioned evidence reviews."""

import base64
import binascii
import hashlib
from datetime import datetime, timezone
from io import BytesIO
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictInt
from sqlalchemy import select

from . import domain
from .batch_review import response
from .guidance import GuidanceError, guide
from .models import Event, Evidence, User, now, uid
from .piece_labels import CONDITIONS, Condition, piece_label
from .schemas import VersionRequest
from .transactions import digest, write_once

MAX_PHOTO = 5 * 1024 * 1024
MAX_UPLOAD = 4 * ((MAX_PHOTO + 2) // 3) + 4096

CAPTURE = guide(
    "How many photos would you like to add? Say or enter a number from 1 to 20.",
    "आप कितनी फ़ोटो जोड़ना चाहेंगे? एक से बीस तक कोई संख्या बोलें या भरें।",
)
STALE = guide(
    "This evidence changed. Refresh and review its current version.",
    "यह साक्ष्य बदल गया। रीफ़्रेश करके मौजूदा संस्करण जाँचें।",
)


class Upload(VersionRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    image_base64: str = Field(min_length=1, max_length=MAX_UPLOAD - 4096)
    piece: StrictInt | None = Field(default=None, gt=0)
    condition: Condition
    notes: str = Field(default="", max_length=1000)
    captured_at: AwareDatetime | None = None


def fail(status, guidance):
    raise GuidanceError(status, guidance["text"]["en"], guidance["text"]["hi"])


def photo_error():
    return GuidanceError(
        422,
        "Choose a valid JPEG, PNG or WebP photo of up to 5 MB.",
        "5 एमबी तक की सही JPEG, PNG या WebP फ़ोटो चुनें।",
    )


def sanitize_photo(encoded):
    try:
        raw = base64.b64decode(encoded, validate=True)
        if len(raw) > MAX_PHOTO:
            raise photo_error()
        with Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as image:
            if (
                image.width * image.height > 25_000_000
                or getattr(image, "n_frames", 1) != 1
            ):
                raise photo_error()
            image = ImageOps.exif_transpose(image).convert("RGB")
            image.thumbnail((2400, 2400))
            image.info.clear()
            output = BytesIO()
            image.save(output, format="JPEG", quality=90)
            return output.getvalue()
    except (
        binascii.Error,
        UnidentifiedImageError,
        OSError,
        ValueError,
        Image.DecompressionBombError,
    ) as error:
        raise photo_error() from error


def photo_path(evidence_id):
    return Path(os.getenv("EVIDENCE_DIR", "tmp/evidence")) / f"{evidence_id}.jpg"


def save_photo(path, photo):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(photo)
            handle.flush()
            os.fsync(handle.fileno())
        except OSError:
            handle.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def iso(value):
    if value is None:
        return None
    return (
        value.replace(tzinfo=timezone.utc).isoformat()
        if value.tzinfo is None
        else value.isoformat()
    )


def view(row):
    return {
        "id": row.id,
        "piece": row.piece_no,
        "label": piece_label(row.batch_id, row.piece_no),
        "condition": row.condition,
        "notes": row.notes,
        "visibility": row.visibility,
        "version": row.version,
        "captured_at": iso(row.captured_at),
        "recorded_at": iso(row.recorded_at),
        "labelled_at": iso(row.labelled_at),
    }


def scope_photos(statement, actor):
    if actor.role != "worker":
        statement = statement.where(Evidence.visibility.in_(("shared", "acknowledged")))
    return statement


def visible(db, actor, batch):
    statement = scope_photos(select(Evidence).where(Evidence.batch_id == batch.id), actor)
    return list(db.scalars(statement.order_by(Evidence.recorded_at, Evidence.id)))


def history_snapshots(event, visible_photos, role):
    if event.type == "evidence_recorded":
        return [event.payload] if role == "worker" else []
    snapshots = event.payload.get("snapshots") or [event.payload.get("snapshot")]
    if role == "worker":
        return [snapshot for snapshot in snapshots if snapshot]
    visible = []
    for snapshot in snapshots:
        photo = visible_photos.get(snapshot["id"]) if snapshot else None
        if photo and snapshot["visibility"] in ("shared", "acknowledged") and (
            snapshot["version"] == photo.version or
            snapshot["visibility"] == "shared" and photo.visibility == "acknowledged" and snapshot["version"] == photo.version - 1
        ):
            visible.append(snapshot)
    return visible


def get(db, actor, batch, evidence_id, *, lock=False):
    statement = select(Evidence).where(
        Evidence.id == evidence_id, Evidence.batch_id == batch.id
    )
    statement = scope_photos(statement, actor)
    if lock:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    row = db.scalar(statement)
    if row is None:
        raise GuidanceError(404, "Evidence not found.", "यह साक्ष्य नहीं मिला।")
    return row


def worker_only(actor):
    if actor.role != "worker":
        raise GuidanceError(
            403,
            "The worker controls capture, labels and sharing.",
            "फ़ोटो, लेबल और साझा करने का नियंत्रण कामगार के पास है।",
        )


def validate_piece(batch, piece):
    if piece is not None and not 1 <= piece <= batch.quantity:
        raise GuidanceError(
            422,
            "Choose a valid piece number from this batch.",
            "इसी बैच का सही पीस नंबर चुनें।",
        )


def append(db, actor, batch, kind, request_id, payload):
    db.add(
        Event(
            batch_id=batch.id,
            actor_id=actor.id,
            type=kind,
            payload=payload,
            request_id=digest([actor.id, request_id]),
        )
    )


def upload(db, actor, batch_id, data):
    worker_only(actor)
    payload = data.model_dump(mode="json", exclude={"image_base64"})
    payload["submitted_sha256"] = hashlib.sha256(data.image_base64.encode()).hexdigest()

    def operation():
        batch = domain.get_batch(db, actor, batch_id, lock=True)
        if batch.version != data.expected_version:
            fail(409, STALE)
        validate_piece(batch, data.piece)
        if data.captured_at and data.captured_at > now():
            raise GuidanceError(
                422,
                "Use a capture time in the past, or leave it blank.",
                "फ़ोटो का बीता हुआ समय भरें या खाली छोड़ें।",
            )
        photo = sanitize_photo(data.image_base64)
        stamp = now()
        row = Evidence(
            id=uid(),
            batch_id=batch.id,
            uploader_id=actor.id,
            piece_no=data.piece,
            condition=data.condition,
            notes=data.notes,
            photo_sha256=hashlib.sha256(photo).hexdigest(),
            captured_at=data.captured_at,
            recorded_at=stamp,
            labelled_at=stamp if data.piece else None,
            version=1,
            visibility="private",
        )
        db.add(row)
        append(db, actor, batch, "evidence_recorded", data.request_id, view(row))
        db.flush()
        try:
            save_photo(photo_path(row.id), photo)
        except OSError as error:
            raise GuidanceError(
                503,
                "The photo could not be saved. Try uploading it again.",
                "फ़ोटो सहेजी नहीं जा सकी। दोबारा अपलोड करें।",
            ) from error
        guidance = guide(
            "Photo saved privately. Review its label before sharing.",
            "फ़ोटो निजी रूप से सहेज ली गई। साझा करने से पहले लेबल जाँचें।",
        )
        return response(
            guidance,
            batch=domain.batch_view(db, batch),
            panel="evidence",
            evidence=view(row),
        )

    return write_once(
        db, actor, data.request_id, f"upload_evidence:{batch_id}", payload, operation
    )


def eligible(db, actor, batch, row, action):
    if action != "acknowledge":
        worker_only(actor)
    if action == "share" and (
        row.visibility != "private" or batch.acknowledgement != "acknowledged"
    ):
        raise GuidanceError(
            409,
            "Share a private photo after the contractor acknowledges batch terms.",
            "ठेकेदार से बैच की पुष्टि मिलने के बाद निजी फ़ोटो साझा करें।",
        )
    if action == "acknowledge" and (
        actor.role != "contractor" or row.visibility != "shared"
    ):
        raise GuidanceError(
            409,
            "Only the contractor can acknowledge an evidence version waiting for review.",
            "समीक्षा के लिए बाकी साक्ष्य के संस्करण की पुष्टि सिर्फ़ ठेकेदार कर सकता है।",
        )


def snapshot(row):
    return digest({**view(row), "photo_sha256": row.photo_sha256})


def photo_descriptions(rows, language, limit=20):
    hindi = language == "hi"
    lines = []
    for row in rows[:limit]:
        label = f"{'पीस' if hindi else 'Piece'} {row.piece_no:02d}" if row.piece_no is not None else None
        condition = CONDITIONS[row.condition][int(hindi)]
        if not hindi:
            condition = condition.lower()
        lines.append(f"{label or ('बिना लेबल की फ़ोटो' if hindi else 'Unlabelled photo')}, {condition}")
    if len(rows) > limit:
        lines.append("बाकी फ़ोटो सूची में हैं" if hindi else "The remaining photos are listed on screen")
    return ("। " if hindi else ". ").join(lines) + ("।" if hindi else ".")


def lookup(db, batch, rows, *, photo=None, acknowledgement=False):
    if not rows:
        guidance = guide("I found no visible photos for this batch.", "इस बैच में आपको दिखने वाली कोई फ़ोटो नहीं मिली।")
    else:
        ack = sum(row.visibility == "acknowledged" for row in rows)
        waiting = sum(row.visibility == "shared" for row in rows)
        private = sum(row.visibility == "private" for row in rows)
        guidance = guide(
            "I checked the photo acknowledgements." if acknowledgement else f"I found {len(rows)} saved {'photo' if len(rows) == 1 else 'photos'}.",
            "मैंने फ़ोटो की पुष्टि देखी।" if acknowledgement else f"मुझे {len(rows)} सहेजी हुई फ़ोटो मिलीं।",
            details={
                "en": f"{photo_descriptions(rows, 'en')} The contractor acknowledged {ack}. {waiting} are waiting for acknowledgement."
                      + (f" {private} are still private." if private else ""),
                "hi": f"{photo_descriptions(rows, 'hi')} ठेकेदार ने {ack} की पुष्टि की है। {waiting} की पुष्टि बाकी है।"
                      + (f" {private} फ़ोटो अभी निजी हैं।" if private else ""),
            },
        )
    return response(guidance, batch=domain.batch_view(db, batch), panel="evidence", **({"evidence": view(photo)} if photo else {}))


def group_preview(db, batch, rows, review):
    contractor = db.get(User, batch.contractor_id).name
    includes_notes = any(row.notes for row in rows)
    guidance = guide(
        "Would you like to share these photos?",
        "क्या आप ये फ़ोटो साझा करना चाहते हैं?",
        details={
            "en": f"Share {len(rows)} photos from batch {batch.id} with {contractor}. {photo_descriptions(rows, 'en')}"
                  + (" Their recorded notes will also be shared. You can review them on screen." if includes_notes else ""),
            "hi": f"{batch.id} बैच की {len(rows)} फ़ोटो {contractor} से साझा करें। {photo_descriptions(rows, 'hi')}"
                  + (" उनके दर्ज नोट भी साझा होंगे। उन्हें स्क्रीन पर देख सकते हैं।" if includes_notes else ""),
        },
    )
    return response(guidance, batch=domain.batch_view(db, batch), panel="evidence", review={
        "id": review["id"], "guidance": guidance, "photos": [view(row) for row in rows], "batch_id": batch.id,
    })


def prepare_group(db, actor, context, batch_id, selection, recipient=None):
    worker_only(actor)
    batch = domain.get_batch(db, actor, batch_id, lock=True)
    contractor = db.get(User, batch.contractor_id)
    if recipient and recipient.casefold() != contractor.name.casefold():
        raise GuidanceError(422, "Photos can be shared with the assigned contractor. Check the recipient.",
                            "फ़ोटो इसी बैच के ठेकेदार से साझा कर सकते हैं। नाम जाँचें।")
    ids = {item["id"] for item in selection}
    if not 2 <= len(ids) <= 20 or len(ids) != len(selection):
        raise GuidanceError(422, "Choose two to twenty distinct photos.", "दो से बीस अलग फ़ोटो चुनें।")
    rows = [get(db, actor, batch, item["id"], lock=True) for item in selection]
    for row, item in zip(rows, selection):
        eligible(db, actor, batch, row, "share")
        if item.get("version") is not None and row.version != item["version"]:
            fail(409, STALE)
    review = {"module": "evidence", "id": uid(), "action": "share_group", "batch_id": batch.id,
              "contractor_id": batch.contractor_id,
              "items": [{"id": row.id, "version": row.version, "hash": snapshot(row)} for row in rows]}
    context.batch_review = review
    return group_preview(db, batch, rows, review)


def group_rows(db, actor, batch, review, *, lock=False):
    worker_only(actor)
    if batch.contractor_id != review["contractor_id"]:
        fail(409, STALE)
    rows = [get(db, actor, batch, item["id"], lock=lock) for item in review["items"]]
    for row, item in zip(rows, review["items"]):
        if row.version != item["version"] or snapshot(row) != item["hash"]:
            fail(409, STALE)
        eligible(db, actor, batch, row, "share")
    return rows


def preview(db, batch, row, review):
    instructions = {
        "label": (
            "Would you like to save this label?",
            "क्या आप यह लेबल सहेजना चाहते हैं?",
        ),
        "share": (
            "Would you like to share this photo?",
            "क्या आप यह फ़ोटो साझा करना चाहते हैं?",
        ),
        "acknowledge": (
            "Can you confirm you’ve seen this photo?",
            "क्या आप पुष्टि करते हैं कि आपने यह फ़ोटो देखी है?",
        ),
    }
    action = review["action"]
    selected = review["piece"] if action == "label" else row.piece_no
    label = piece_label(batch.id, selected)
    guidance = guide(
        *instructions[action],
        details={
            "en": f"{label or 'Unlabelled photo'}. Recorded condition: {CONDITIONS[row.condition][0]}. {row.notes}",
            "hi": f"{label or 'बिना लेबल की फ़ोटो'}। दर्ज हालत: {CONDITIONS[row.condition][1]}। {row.notes}",
        },
    )
    return response(
        guidance,
        batch=domain.batch_view(db, batch),
        panel="evidence",
        review={"id": review["id"], "guidance": guidance},
        evidence=view(row),
    )


def prepare(
    db,
    actor,
    context,
    batch_id,
    evidence_id,
    action,
    *,
    piece=None,
    expected_version=None,
):
    batch = domain.get_batch(db, actor, batch_id, lock=True)
    row = get(db, actor, batch, evidence_id, lock=True)
    eligible(db, actor, batch, row, action)
    if expected_version is not None and row.version != expected_version:
        fail(409, STALE)
    if action == "label":
        validate_piece(batch, piece)
        if piece == row.piece_no:
            raise GuidanceError(
                409, "Choose a different piece label.", "कोई अलग पीस लेबल चुनें।"
            )
    context.batch_review = {
        "module": "evidence",
        "id": uid(),
        "action": action,
        "batch_id": batch.id,
        "evidence_id": row.id,
        "version": row.version,
        "hash": snapshot(row),
        "piece": piece,
    }
    return preview(db, batch, row, context.batch_review)


def recover(db, actor, review):
    try:
        batch = domain.get_batch(db, actor, review["batch_id"])
        if review["action"] == "share_group":
            return group_preview(db, batch, group_rows(db, actor, batch, review), review)
        row = get(db, actor, batch, review["evidence_id"])
        if row.version == review["version"] and snapshot(row) == review["hash"]:
            return preview(db, batch, row, review)
    except GuidanceError:
        pass
    return response(STALE, review={"id": review["id"], "guidance": STALE})


def decide(db, actor, context, review_id, decision, request_id):
    review = context.batch_review
    if review["id"] != review_id:
        fail(409, STALE)
    context.batch_review = None
    if decision != "yes":
        return response(
            guide("Evidence review closed.", "साक्ष्य की समीक्षा बंद हुई।"), review=None
        )
    batch = domain.get_batch(db, actor, review["batch_id"], lock=True)
    if review["action"] == "share_group":
        rows = group_rows(db, actor, batch, review, lock=True)
        for row in rows:
            row.visibility = "shared"
            row.version += 1
        append(db, actor, batch, "evidence_share_group", request_id, {
            "snapshots": [view(row) for row in rows], "previous_hashes": [item["hash"] for item in review["items"]],
        })
        return response(guide(
            f"Shared {len(rows)} photos. The contractor can acknowledge each photo separately.",
            f"{len(rows)} फ़ोटो साझा की गईं। ठेकेदार हर फ़ोटो की अलग पुष्टि कर सकते हैं।",
        ), batch=domain.batch_view(db, batch), panel="evidence", review=None)
    row = get(db, actor, batch, review["evidence_id"], lock=True)
    action = review["action"]
    eligible(db, actor, batch, row, action)
    if row.version != review["version"] or snapshot(row) != review["hash"]:
        fail(409, STALE)
    if action == "label":
        row.piece_no = review["piece"]
        row.labelled_at = now() if row.piece_no else None
        row.visibility = "private"
        guidance = guide(
            "Label updated. This version is private until you share it.",
            "लेबल अपडेट हुआ। नया संस्करण साझा करने तक निजी है।",
        )
    elif action == "share":
        row.visibility = "shared"
        guidance = guide(
            "Photo shared. Contractor acknowledgement is pending.",
            "फ़ोटो साझा हुई। ठेकेदार की पुष्टि बाकी है।",
        )
    else:
        row.visibility = "acknowledged"
        guidance = guide(
            "Evidence acknowledgement recorded.", "साक्ष्य देखने की पुष्टि दर्ज हुई।"
        )
    row.version += 1
    append(
        db,
        actor,
        batch,
        f"evidence_{action}",
        request_id,
        {"snapshot": view(row), "previous_hash": review["hash"]},
    )
    return response(
        guidance,
        batch=domain.batch_view(db, batch),
        panel="evidence",
        review=None,
        evidence=view(row),
    )
