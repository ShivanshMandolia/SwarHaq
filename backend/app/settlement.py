"""Versioned contractor proposals and independent worker decisions."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, ValidationError
from sqlalchemy import select

from . import domain, evidence
from .batch_review import response
from .guidance import GuidanceError, amount, guide
from .models import Event, Evidence, SettlementProposal, User, uid
from .piece_labels import PieceFinding, piece_label
from .transactions import digest


class ReturnFields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    accepted: StrictInt = Field(ge=0, le=1000000)
    rework: StrictInt = Field(default=0, ge=0, le=1000000)
    rejected: StrictInt = Field(default=0, ge=0, le=1000000)
    disputed: StrictInt = Field(default=0, ge=0, le=1000000)
    reason: str = Field(default="", max_length=500)
    rework_instruction: str = Field(default="", max_length=500)
    findings: list[PieceFinding] = Field(default_factory=list, max_length=200)


class PaymentFields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    amount_paise: StrictInt = Field(gt=0, le=100000000000000)
    reference: str = Field(min_length=1, max_length=80)


STALE = guide(
    "This review is out of date. Refresh and open the current batch review.",
    "यह समीक्षा पुरानी है। पेज रीफ़्रेश करके मौजूदा बैच की समीक्षा खोलें।",
)

def stale():
    raise GuidanceError(409, STALE["text"]["en"], STALE["text"]["hi"])


def pending(db, batch):
    return db.scalar(
        select(SettlementProposal).where(
            SettlementProposal.batch_id == batch.id,
            SettlementProposal.status == "pending",
        )
    )


def eligible(db, actor, batch_id, action, *, lock=False):
    role = "worker" if action == "review" else "contractor"
    if actor.role != role:
        raise GuidanceError(
            403,
            "The contractor proposes returns or payments. The worker confirms receipt or accepted work.",
            "ठेकेदार वापसी या भुगतान का प्रस्ताव देता है। कामगार भुगतान मिलने या स्वीकृत काम की पुष्टि करता है।",
        )
    batch = domain.get_batch(db, actor, batch_id, lock=lock)
    if batch.is_demo:
        raise GuidanceError(
            409,
            "This historical example is read-only. Use an active batch.",
            "इस पुराने उदाहरण को सिर्फ़ देख सकते हैं। सक्रिय बैच चुनें।",
        )
    if batch.acknowledgement != "acknowledged":
        raise GuidanceError(
            409,
            "The contractor must acknowledge the issue terms first.",
            "पहले ठेकेदार को बैच की शर्तों की पुष्टि करनी होगी।",
        )
    return batch


def validate(db, batch, action, data):
    if pending(db, batch):
        raise GuidanceError(
            409,
            "The worker must decide the pending proposal first.",
            "कामगार को पहले बाकी प्रस्ताव पर फैसला करना होगा।",
        )
    totals = domain.projection(db, batch)
    try:
        fields = (ReturnFields if action == "return" else PaymentFields).model_validate(
            data
        )
    except ValidationError:
        if action == "return":
            raise GuidanceError(
                422,
                "Check the whole-piece counts and the conditions for any linked labels.",
                "पीस की पूरी गिनती और हर जुड़े लेबल की हालत जाँचें।",
            ) from None
        raise GuidanceError(
            422,
            "Enter a positive payment amount and its reference.",
            "शून्य से अधिक भुगतान की रकम और उसका संदर्भ भरें।",
        ) from None
    payload = fields.model_dump()
    if action == "return":
        if totals["return_confirmed"]:
            raise GuidanceError(
                409,
                "This batch already has a confirmed return.",
                "इस बैच की वापसी की पुष्टि हो चुकी है।",
            )
        if sum(payload[key] for key in domain.OUTCOMES) != batch.quantity:
            raise GuidanceError(
                422,
                f"The outcomes must add up to the {batch.quantity} issued pieces.",
                f"वापसी के नतीजों का जोड़ दिए गए {batch.quantity} पीस होना चाहिए।",
            )
        if fields.accepted != batch.quantity and not fields.reason:
            raise GuidanceError(
                422,
                "Give a reason for the pieces that were not accepted.",
                "जिन पीस को स्वीकार नहीं किया गया, उनका कारण भरें।",
            )
        findings = fields.findings
        if (
            len({finding.piece for finding in findings}) != len(findings)
            or any(finding.piece > batch.quantity for finding in findings)
            or any(
                sum(finding.outcome == key for finding in findings) > payload[key]
                for key in ("rework", "rejected", "disputed")
            )
        ):
            raise GuidanceError(
                422,
                "Each piece label must be in this batch, appear once, and fit its outcome count.",
                "हर पीस का लेबल इसी बैच का हो, एक बार आए और उसकी गिनती के भीतर हो।",
            )
        if not findings:
            payload.pop("findings")  # Existing Phase 3 reviews keep their exact hash.
        if not fields.rework_instruction:
            payload.pop("rework_instruction")
        elif not fields.rework:
            raise GuidanceError(422, "Set a rework count before adding rework instructions.", "दोबारा काम की हिदायत से पहले उसकी गिनती दर्ज करें।")
        return {**payload, "rate_paise": batch.rate_paise}

    payments = db.scalars(
        select(SettlementProposal).where(
            SettlementProposal.batch_id == batch.id,
            SettlementProposal.kind == "payment",
            SettlementProposal.status == "confirmed",
        )
    )
    if any(
        p.payload["reference"].casefold() == fields.reference.casefold()
        for p in payments
    ):
        raise GuidanceError(
            409,
            "This payment reference has already been confirmed for this batch.",
            "इस बैच में इस भुगतान संदर्भ की पुष्टि पहले हो चुकी है।",
        )
    if not totals["return_confirmed"] or fields.amount_paise > totals["balance_paise"]:
        raise GuidanceError(
            422,
            "Payment must fit within this batch's confirmed outstanding wages.",
            "भुगतान इस बैच की पुष्टि हुई बाकी मज़दूरी के भीतर होना चाहिए।",
        )
    return payload


def details_for(payload, kind, language, *, include_terms=False):
    if kind == "payment":
        value = amount(payload["amount_paise"], language)
        reference = payload.get("reference") if include_terms else None
        if language == "en":
            return f"The payment amount is {value}." + (f" Payment reference: {reference}." if reference else "")
        return f"भुगतान की रकम {value} है।" + (f" भुगतान का संदर्भ: {reference}।" if reference else "")
    value = amount(payload["accepted"] * payload["rate_paise"], language)
    reason = payload.get("reason") if include_terms else None
    rework_instruction = payload.get("rework_instruction") if include_terms else None
    rate = payload["rate_paise"]
    amount_text = ""
    if include_terms:
        rework, rejected, disputed = (amount(payload.get(key, 0) * rate, language) for key in ("rework", "rejected", "disputed"))
        amount_text = (
            f" Rework value is {rework} if accepted later. Rejected value is {rejected}. Disputed value is {disputed}."
            if language == "en" else f" दोबारा काम बाद में स्वीकार हो तो उसकी रकम {rework} होगी। अस्वीकृत काम की रकम {rejected} है। विवादित रकम {disputed} है।"
        )
    if language == "en":
        return (
            f"{payload['accepted']} pieces were accepted and {payload['rejected']} were rejected. "
            f"{payload['rework']} pieces need rework and {payload['disputed']} are under dispute. "
            f"The accepted work is worth {value}." + amount_text + (f" Recorded reason: {reason}." if reason else "")
            + (f" Rework requested: {rework_instruction}." if rework_instruction else "")
        )
    return (
        f"{payload['accepted']} पीस स्वीकार किए गए और {payload['rejected']} पीस अस्वीकार हुए। "
        f"{payload['rework']} पीस दोबारा बनाने हैं और {payload['disputed']} पीस पर विवाद है। "
        f"स्वीकार किए गए काम की रकम {value} है।" + amount_text + (f" दर्ज कारण: {reason}।" if reason else "")
        + (f" दोबारा काम: {rework_instruction}।" if rework_instruction else "")
    )


def preview(db, batch, review):
    worker_review = review["action"] == "review"
    if worker_review:
        question = (
            ("Did you receive the payment shown on screen?", "क्या स्क्रीन पर दिखाया गया भुगतान आपको मिला?")
            if review["kind"] == "payment"
            else ("Do you confirm the accepted pieces shown on screen?", "क्या आप स्क्रीन पर दिखाए गए स्वीकार किए गए पीस की पुष्टि करते हैं?")
        )
    else:
        question = (
            ("Would you like to send this payment declaration to the worker?", "क्या आप भुगतान की यह जानकारी कामगार को भेजना चाहते हैं?")
            if review["kind"] == "payment"
            else ("Would you like to send this return proposal to the worker?", "क्या आप वापसी का यह प्रस्ताव कामगार को भेजना चाहते हैं?")
        )
    guidance = guide(
        *question,
        details={
            lang: details_for(review["payload"], review["kind"], lang, include_terms=True)
            for lang in ("en", "hi")
        },
    )
    return response(
        guidance,
        batch=domain.batch_view(db, batch),
        panel="settlement",
        review={
            "id": review["id"],
            "guidance": guidance,
            "batch_id": batch.id,
            "settlement_kind": review["kind"],
            "negative_label": "Decline proposal" if worker_review else None,
            **({"return_fields": {key: value for key, value in review["payload"].items() if key != "rate_paise"}}
               if review["action"] == "return" else {}),
            **({"payment_fields": review["payload"]} if review["action"] == "payment" else {}),
            "findings": [
                {**item, "label": piece_label(batch.id, item["piece"])}
                for item in review["payload"].get("findings", [])
            ],
        },
    )


def prepare(
    db, actor, context, batch_id, action, data, expected_version=None, kind=None, reported_amount=None
):
    batch = eligible(db, actor, batch_id, action, lock=True)
    if expected_version is not None and expected_version != batch.version:
        stale()
    if action == "review":
        proposal = pending(db, batch)
        if not proposal or (kind and kind != proposal.kind):
            raise GuidanceError(
                409,
                "There is no matching proposal waiting for review.",
                "समीक्षा के लिए ऐसा कोई प्रस्ताव बाकी नहीं है।",
            )
        kind, payload = proposal.kind, proposal.payload
        if reported_amount is not None and payload.get("amount_paise") != reported_amount:
            raise GuidanceError(
                409, "That amount differs from the pending payment. Check the proposal before confirming.",
                "यह रकम बाकी भुगतान प्रस्ताव से अलग है। पुष्टि से पहले प्रस्ताव जाँचें।",
            )
    else:
        proposal = None
        kind, payload = action, validate(db, batch, action, data)
    review = {
        "module": "settlement",
        "id": uid(),
        "batch_id": batch.id,
        "version": batch.version,
        "action": action,
        "kind": kind,
        "payload": payload,
        "proposal_id": proposal.id if proposal else None,
        "snapshot_hash": proposal.snapshot_hash if proposal else digest(payload),
    }
    context.batch_review = review
    saved = context.voice_context or {}
    if (saved.get("pending") or {}).get("tool") == "return_review":
        context.voice_context = {**saved, "pending": None, "question": None, "question_key": None}
    return preview(db, batch, review)


def recover(db, actor, review):
    try:
        batch = eligible(db, actor, review["batch_id"], review["action"])
        if batch.version == review["version"]:
            return preview(db, batch, review)
    except GuidanceError:
        pass
    return response(STALE, review={"id": review["id"], "guidance": STALE})


def decide(db, actor, context, review_id, decision, request_id):
    review = context.batch_review
    if review_id != review["id"]:
        stale()
    action, kind, payload = (review[k] for k in ("action", "kind", "payload"))
    if decision == "cancel" or (action != "review" and decision == "no"):
        context.batch_review = None
        return response(
            guide(
                "Review closed. The record is unchanged.",
                "समीक्षा बंद हुई। रिकॉर्ड वैसा ही है।",
            ),
            review=None,
        )
    batch = eligible(db, actor, review["batch_id"], action, lock=True)
    if batch.version != review["version"]:
        stale()
    batch.version += 1
    if action == "review":
        proposal = pending(db, batch)
        if (
            not proposal
            or proposal.id != review["proposal_id"]
            or proposal.snapshot_hash != review["snapshot_hash"]
            or proposal.batch_version != review["version"]
            or proposal.proposer_id == actor.id
        ):
            stale()
        status = "confirmed" if decision == "yes" else "declined"
        proposal.status = status
    else:
        validated = validate(
            db,
            batch,
            action,
            {key: value for key, value in payload.items() if key != "rate_paise"},
        )
        if digest(validated) != review["snapshot_hash"]:
            stale()
        proposal = SettlementProposal(
            id=uid(),
            batch_id=batch.id,
            proposer_id=actor.id,
            kind=kind,
            payload=payload,
            snapshot_hash=review["snapshot_hash"],
            batch_version=batch.version,
        )
        db.add(proposal)
        status = "proposed"
    event_metadata = {}
    if kind == "return" and status == "proposed":
        pieces = {item["piece"] for item in payload.get("findings", [])}
        # The batch lock serializes uploads, relabels, and this return.
        # Capture their actual ordering even if the host clock changes.
        associations = db.scalars(select(Evidence).where(
            Evidence.batch_id == batch.id, Evidence.piece_no.in_(pieces),
            Evidence.labelled_at.is_not(None),
        )) if pieces else ()
        event_metadata["evidence_at_return"] = {
            photo.id: photo.labelled_at.isoformat() for photo in associations
        }
    db.add(
        Event(
            batch_id=batch.id,
            actor_id=actor.id,
            type=f"{kind}_{status}",
            payload={
                **payload,
                **event_metadata,
                "proposal_id": proposal.id,
                "batch_version": batch.version,
                "snapshot_hash": proposal.snapshot_hash,
            },
            request_id=digest([actor.id, request_id]),
        )
    )
    db.flush()
    context.batch_review = None
    labels = {
        "proposed": (
            "Proposal sent. The worker’s confirmation is pending.",
            "प्रस्ताव भेज दिया। कामगार की पुष्टि बाकी है।",
        ),
        "declined": (
            "Proposal declined. Confirmed wages and receipts are unchanged.",
            "प्रस्ताव अस्वीकार हुआ। पुष्टि हुई मज़दूरी और भुगतान पहले जैसे हैं।",
        ),
        "confirmed": (
            (
                "Return confirmed. The wage breakdown is updated.",
                "वापसी की पुष्टि हुई। मज़दूरी का हिसाब अपडेट हुआ।",
            )
            if kind == "return"
            else (
                "Receipt confirmed. The outstanding amount is updated.",
                "भुगतान मिलने की पुष्टि हुई। बाकी रकम अपडेट हुई।",
            )
        ),
    }
    row = domain.batch_view(db, batch)
    guidance = guide(
        *labels[status],
        details={lang: details_for(payload, kind, lang) for lang in ("en", "hi")},
    )
    return response(guidance, batch=row, panel="settlement", review=None)


def timeline(db, actor, batch_id):
    batch = domain.get_batch(db, actor, batch_id)
    events = domain.batch_events(db, batch)
    visible_photos = {photo.id: photo for photo in evidence.visible(db, actor, batch)}
    rows = []
    for event in events:
        payload = event.payload
        entry = {"type": event.type, "at": event.created_at.isoformat(), "actor": db.get(User, event.actor_id).name}
        if event.type.startswith("issue_") or event.type == "demo_issue":
            if actor.role == "contractor" and event.type == "issue_recorded" and payload.get("snapshot", {}).get("visibility") == "private":
                continue
            rows.append(entry)
        elif event.type.startswith("evidence_"):
            snapshots = evidence.history_snapshots(event, visible_photos, actor.role)
            if snapshots:
                rows.append({**entry, "photo_labels": [photo["label"] for photo in snapshots]})
        elif event.type.startswith(("return_", "payment_")) or event.type in ("demo_outcome", "demo_payment_confirmed"):
            kind = (
                "return"
                if event.type.startswith("return_") or event.type == "demo_outcome"
                else "payment"
            )
            rows.append(
                {
                    **entry,
                    "details": {
                        lang: details_for(
                            {
                                **dict.fromkeys(domain.OUTCOMES, 0),
                                "rate_paise": batch.rate_paise,
                                **payload,
                            },
                            kind,
                            lang,
                        )
                        for lang in ("en", "hi")
                    },
                    "reason": payload.get("reason"),
                    "rework_instruction": payload.get("rework_instruction"),
                    "findings": [
                        {**item, "label": piece_label(batch.id, item["piece"])}
                        for item in payload.get("findings", [])
                    ],
                }
            )
    current = pending(db, batch)
    return {
        "batch": domain.batch_view(db, batch),
        "events": rows,
        "pending": (
            {"kind": current.kind, "payload": current.payload, "at": current.created_at.isoformat()} if current else None
        ),
    }


def rejection_guidance(db, actor, batch_id):
    result = timeline(db, actor, batch_id)
    count = result["batch"]["outcomes"]["rejected"]
    if not count:
        return guide(
            "There are no confirmed rejections for this batch.",
            "इस बैच के लिए किसी पीस की अस्वीकृति की पुष्टि नहीं हुई है।",
        )
    # Phase 4 stores one reason per return and optional piece-specific findings.
    reasons = list(dict.fromkeys(
        entry["reason"] for entry in result["events"]
        if entry["type"] in ("return_confirmed", "demo_outcome") and entry["reason"]
    ))
    recorded = " / ".join(reasons)
    labels = ", ".join(dict.fromkeys(
        item["label"] for entry in result["events"]
        if entry["type"] in ("return_confirmed", "demo_outcome")
        for item in entry["findings"] if item["outcome"] == "rejected"
    ))
    return guide(
        "I opened the recorded return details.",
        "मैंने दर्ज वापसी का विवरण खोल दिया है।",
        details={
            "en": f"{count} pieces were rejected. " + (
                f"The recorded reason for the return exceptions is: {recorded}."
                if recorded else "No reason was recorded."
            ) + (f" Recorded piece labels: {labels}." if labels else ""),
            "hi": f"{count} पीस अस्वीकृत हुए। " + (
                f"वापसी में दर्ज वजह है: {recorded}।" if recorded else "कोई वजह दर्ज नहीं है।"
            ) + (f" दर्ज पीस नंबर: {labels}।" if labels else ""),
        },
    )


def timeline_guidance(db, actor, row):
    result = timeline(db, actor, row["id"])
    entries = [
        entry for entry in result["events"]
        if entry["type"] in ("return_confirmed", "payment_confirmed", "demo_outcome", "demo_payment_confirmed")
    ]
    guidance = financial_guidance(row, "timeline")
    for lang in ("en", "hi"):
        before = "Confirmed events. " if lang == "en" else "पुष्टि हुई घटनाएँ। "
        if entries:
            guidance["details"][lang] = (
                before + ". ".join(entry["details"][lang] for entry in entries)
                + ". " + guidance["details"][lang]
            )
    return guidance


def financial_guidance(row, panel):
    navigation = {
        "timeline": (
            "The financial timeline is open. Check each event and its effect on wages.",
            "हिसाब का क्रम खुल गया है। हर घटना और मज़दूरी पर उसका असर देखें।",
        ),
        "receipt": (
            "Review the receipt before opening WhatsApp.",
            "WhatsApp खोलने से पहले रसीद जाँचें।",
        ),
        "settlement": (
            "I’ve opened the wage summary for this batch.",
            "मैंने इस बैच का हिसाब खोल दिया है।",
        ),
    }
    fields = {
        "potential_paise": ("The full batch could earn {}.", "पूरे बैच से {} की कमाई हो सकती है।"),
        "payable_paise": ("The confirmed wages come to {}.", "{} की मज़दूरी पक्की हो चुकी है।"),
        "received_paise": ("The worker has received {}.", "कामगार को {} मिल चुके हैं।"),
        "balance_paise": ("The worker has {} left to receive.", "कामगार को {} मिलने बाकी हैं।"),
        "rework_paise": ("The work to redo has a conditional value of {}.", "दोबारा किए जाने वाले काम की शर्त वाली रकम {} है।"),
        "disputed_paise": ("The amount under dispute is {}.", "{} की रकम पर विवाद है।"),
    }
    return guide(
        *navigation[panel],
        details={
            lang: " ".join(
                sentences[i].format(amount(row[key], lang))
                for key, sentences in fields.items()
            )
            for i, lang in enumerate(("en", "hi"))
        },
    )


def receipt(db, actor, batch_id):
    batch = domain.get_batch(db, actor, batch_id)
    row = domain.batch_view(db, batch)
    if not row["received_paise"]:
        raise GuidanceError(
            409,
            "A confirmed payment receipt is required before sharing.",
            "साझा करने से पहले भुगतान मिलने की पुष्टि ज़रूरी है।",
        )
    labels = {
        "en": ("Confirmed payable", "Confirmed received", "Confirmed outstanding", "Conditional rework", "Disputed", "Rejected"),
        "hi": ("पुष्टि हुई मज़दूरी", "मिला भुगतान", "पुष्टि हुई बाकी रकम", "शर्त वाला दोबारा काम", "विवादित रकम", "अस्वीकृत काम"),
    }
    return {
        "text": {
            lang: "\n".join(
                [
                    f"SwarHaq · {batch.id}",
                    batch.item,
                    (f"{batch.quantity} pieces at {amount(batch.rate_paise, lang)} each. {row['outcomes']['accepted']} accepted."
                     if lang == "en" else f"{batch.quantity} पीस, प्रति पीस {amount(batch.rate_paise, lang)}। {row['outcomes']['accepted']} पीस स्वीकृत।"),
                    *[
                        f"{label}: {amount(row[key], lang)}"
                        for label, key in zip(
                            names, ("payable_paise", "received_paise", "balance_paise", "rework_paise", "disputed_paise", "rejected_paise")
                        )
                    ],
                ]
            )
            for lang, names in labels.items()
        },
        "guidance": financial_guidance(row, "receipt"),
    }
