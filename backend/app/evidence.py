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
from .models import Event, Evidence, now, uid
from .piece_labels import CONDITIONS, Condition, piece_label
from .schemas import VersionRequest
from .transactions import digest, write_once

MAX_PHOTO = 5 * 1024 * 1024
MAX_UPLOAD = 4 * ((MAX_PHOTO + 2) // 3) + 4096

CAPTURE = guide(
    "Choose Camera or Upload a photo. Enter the condition and, if you know it, the piece number. Review the photo, then save it privately.",
    "कैमरा चुनें या फ़ोटो अपलोड करें। हालत और पता हो तो पीस नंबर भरें। तस्वीर जाँचकर निजी रूप से सहेजें।",
)
LOOKUP = guide(
    "Evidence is open. Choose a photo to review its label and recorded time.",
    "साक्ष्य खुल गए हैं। लेबल और दर्ज होने का समय देखने के लिए फ़ोटो चुनें।",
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


def visible(db, actor, batch):
    statement = select(Evidence).where(Evidence.batch_id == batch.id)
    if actor.role != "worker":
        statement = statement.where(Evidence.visibility.in_(("shared", "acknowledged")))
    return list(db.scalars(statement.order_by(Evidence.recorded_at, Evidence.id)))


def get(db, actor, batch, evidence_id, *, lock=False):
    statement = select(Evidence).where(
        Evidence.id == evidence_id, Evidence.batch_id == batch.id
    )
    if actor.role != "worker":
        statement = statement.where(Evidence.visibility.in_(("shared", "acknowledged")))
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


def preview(db, batch, row, review):
    instructions = {
        "label": (
            "Check the new piece label. Send yes to save it, or no to cancel.",
            "नया पीस लेबल जाँचें। सहेजने के लिए हाँ, या रद्द करने के लिए नहीं भेजें।",
        ),
        "share": (
            "Review the photo and notes. Send yes to share this version with the contractor, or no to cancel.",
            "फ़ोटो और नोट जाँचें। यह संस्करण ठेकेदार से साझा करने के लिए हाँ, या रद्द करने के लिए नहीं भेजें।",
        ),
        "acknowledge": (
            "Review the shared photo. Send yes to record that you saw it, or no to cancel.",
            "साझा फ़ोटो जाँचें। आपने इसे देखा है यह दर्ज करने के लिए हाँ, या रद्द करने के लिए नहीं भेजें।",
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
