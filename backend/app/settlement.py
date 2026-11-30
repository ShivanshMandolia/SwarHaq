"""Versioned contractor proposals and independent worker decisions."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, ValidationError
from sqlalchemy import select

from . import domain
from .batch_review import response
from .guidance import GuidanceError, amount, guide
from .models import Event, SettlementProposal, uid
from .piece_labels import PieceFinding, piece_label
from .transactions import digest


class ReturnFields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    accepted: StrictInt = Field(ge=0, le=1000000)
    rework: StrictInt = Field(default=0, ge=0, le=1000000)
    rejected: StrictInt = Field(default=0, ge=0, le=1000000)
    disputed: StrictInt = Field(default=0, ge=0, le=1000000)
    reason: str = Field(default="", max_length=500)
    findings: list[PieceFinding] = Field(default_factory=list, max_length=200)


class PaymentFields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    amount_paise: StrictInt = Field(gt=0, le=100000000000000)
    reference: str = Field(min_length=1, max_length=80)


STALE = guide(
    "This review is out of date. Refresh and open the current batch review.",
    "यह समीक्षा पुरानी है। पेज रीफ़्रेश करके मौजूदा बैच की समीक्षा खोलें।",
)

OUTCOME_HI = {
    "accepted": "स्वीकृत",
    "rework": "दोबारा काम",
    "rejected": "अस्वीकृत",
    "disputed": "विवादित",
}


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


def details_for(payload, kind, language):
    if kind == "payment":
        value = amount(payload["amount_paise"], language)
        return f"Payment: {value}." if language == "en" else f"भुगतान {value}।"
    labels = domain.OUTCOMES if language == "en" else OUTCOME_HI.values()
    breakdown = ", ".join(
        f"{label}: {payload[key]}" for key, label in zip(domain.OUTCOMES, labels)
    )
    value = amount(payload["accepted"] * payload["rate_paise"], language)
    if language == "en":
        return f"{breakdown}. Accepted value: {value}."
    return f"{breakdown}। स्वीकृत काम की रकम {value}।"


def preview(db, batch, review):
    worker_review = review["action"] == "review"
    guidance = guide(
        (
            "Review the proposal. Send yes if you agree, no to decline it, or cancel to leave it pending."
            if worker_review
            else "Check the proposal. Send yes to submit it to the worker, or no to cancel."
        ),
        (
            "प्रस्ताव जाँचें। सहमत हों तो हाँ, असहमत हों तो नहीं, या बाद में फैसला करने के लिए रद्द करें।"
            if worker_review
            else "प्रस्ताव जाँचें। कामगार को भेजने के लिए हाँ, या रद्द करने के लिए नहीं भेजें।"
        ),
        details={
            lang: details_for(review["payload"], review["kind"], lang)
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
            "negative_label": "Decline proposal" if worker_review else None,
            "findings": [
                {**item, "label": piece_label(batch.id, item["piece"])}
                for item in review["payload"].get("findings", [])
            ],
        },
    )


def prepare(
    db, actor, context, batch_id, action, data, expected_version=None, kind=None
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
    db.add(
        Event(
            batch_id=batch.id,
            actor_id=actor.id,
            type=f"{kind}_{status}",
            payload={
                **payload,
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
    rows = []
    for event in events:
        payload = event.payload
        if event.type.startswith("issue_"):
            rows.append({"type": event.type, "at": event.created_at.isoformat()})
        elif event.type.startswith(("return_", "payment_", "demo_")):
            kind = (
                "return"
                if event.type.startswith("return_") or event.type == "demo_outcome"
                else "payment"
            )
            rows.append(
                {
                    "type": event.type,
                    "at": event.created_at.isoformat(),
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
            {"kind": current.kind, "payload": current.payload} if current else None
        ),
    }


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
            "The batch balance is open. Choose Read details aloud for a private readback.",
            "बैच का हिसाब खुल गया है। अकेले में विवरण सुनें दबाएं।",
        ),
    }
    fields = {
        "potential_paise": ("Potential value", "संभावित कमाई"),
        "payable_paise": ("Confirmed payable", "पुष्टि हुई मज़दूरी"),
        "received_paise": ("Confirmed received", "मिला भुगतान"),
        "balance_paise": ("Confirmed outstanding", "पुष्टि हुई बाकी रकम"),
        "rework_paise": ("Rework", "दोबारा काम"),
        "disputed_paise": ("Disputed", "विवादित"),
    }
    return guide(
        *navigation[panel],
        details={
            lang: ". ".join(
                f"{labels[i]}: {amount(row[key], lang)}"
                for key, labels in fields.items()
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
        "en": ("Confirmed payable", "Confirmed received", "Confirmed outstanding"),
        "hi": ("पुष्टि हुई मज़दूरी", "मिला भुगतान", "पुष्टि हुई बाकी रकम"),
    }
    return {
        "text": {
            lang: "\n".join(
                [
                    f"SwarHaq · {batch.id}",
                    *[
                        f"{label}: {amount(row[key], lang)}"
                        for label, key in zip(
                            names, ("payable_paise", "received_paise", "balance_paise")
                        )
                    ],
                ]
            )
            for lang, names in labels.items()
        },
        "guidance": financial_guidance(row, "receipt"),
    }
