"""Build actor-scoped context and route validated proposals to existing services."""

from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select

from .. import batch_review, batches, domain, evidence, evidence_analysis, settlement
from ..guidance import QUESTIONS, GuidanceError, guide
from ..models import Batch, Event, User
from . import assistance, client_commands, history
from .intent import Proposal, allowed_tools

RECORD_LIMIT = 12
HISTORY_LIMIT = 6
ISSUE_FIELDS = (
    "batch_id", "issued_date", "due_date", "item", "quantity", "rate_paise",
    "material_notes", "visibility",
)
SETTLEMENT_FIELDS = {
    "return": ("accepted", "rework", "rejected", "disputed", "reason", "findings"),
    "payment": ("amount_paise", "reference"),
}
BATCH_ACTIONS = {
    "share_batch": "share",
    "acknowledge_batch": "acknowledge",
    "decline_batch": "decline",
}
EVIDENCE_ACTIONS = {
    "evidence_label": "label",
    "evidence_share": "share",
    "evidence_acknowledge": "acknowledge",
}
CLIENT_ACTIONS = {
    "replay", "read_details", "language", "camera_open", "camera_capture",
    "camera_close", "photo_save", "whatsapp_prepare",
}
REPEATABLE_READS = {"query", "list_work", "history", "help", "balance", "timeline", "rejection_reason", "evidence_lookup", "discrepancies"}
LOCAL_FIELDS = {"public_answer", "answer_section"}

CLARIFICATIONS = {
    "history_date": ("Do you mean that date this month? You can also tell me the month and year.", "क्या आप इस महीने की उस तारीख की बात कर रहे हैं? महीना और साल भी बता सकते हैं।"),
    "history_metric": ("Would you like to hear about the work from that day, payments received, or both?", "उस तारीख का काम बताऊँ, मिला भुगतान बताऊँ, या दोनों?"),
    "intent": ("What would you like me to help with?", "मैं किस काम में आपकी मदद करूँ?"),
    "batch": ("Which batch do you mean?", "आप किस बैच की बात कर रहे हैं?"),
    "contractor": ("Which contractor gave you the work?", "आपको काम किस ठेकेदार ने दिया?"),
    "photo": ("Which photo do you mean?", "आप किस फ़ोटो की बात कर रहे हैं?"),
    "piece": ("What is the piece number?", "पीस का नंबर क्या है?"),
    "reason": ("Why were those pieces rejected, disputed or sent for rework?", "इन पीस को लौटाने, विवाद में रखने या दोबारा काम का कारण क्या है?"),
    "accepted": ("How many pieces were accepted?", "कितने पीस स्वीकृत हुए?"),
    "amount": ("How much was the payment in rupees?", "कितने रुपये का भुगतान हुआ?"),
    "reference": ("What is the payment reference?", "भुगतान का संदर्भ क्या है?"),
    "language": ("Would you like Hindi or English?", "आप हिंदी सुनना चाहेंगे या अंग्रेज़ी?"),
    "issue_date": ("When did you receive the work?", "आपको काम कब मिला?"),
    "condition": ("What condition should I record for the photo?", "फ़ोटो में पीस की क्या हालत दर्ज करूँ?"),
    "label": ("What is the new piece number, or should I remove the label?", "नया पीस नंबर क्या है, या लेबल हटा दूँ?"),
}
for question, field in (("item", "item"), ("quantity", "quantity"), ("rate", "rate_paise"), ("deadline", "due_date")):
    text = QUESTIONS[field]["text"]
    CLARIFICATIONS[question] = (text["en"], text["hi"])


def ask(question, pending=None):
    wording = CLARIFICATIONS[question]
    if question == "history_date" and pending and pending.get("reports"):
        candidate = pending["reports"][0].get("start")
        if candidate and pending["reports"][0].get("end") == candidate:
            wording = (f"Do you mean {candidate}? If not, which date?", f"क्या आप {candidate} की बात कर रहे हैं? अगर दूसरी तारीख है तो बताइए।")
    return {
        **batch_review.response(guide(*wording)),
        "_question": question,
        "_pending": pending,
    }


def memory(context):
    return context.voice_context or {}


def list_parties(db):
    return list(db.scalars(select(User).where(User.role == "contractor").order_by(User.name, User.id)))


def selected_batch(db, actor, turn, context):
    batch_id = turn.selected_batch or memory(context).get("batch")
    if batch_id:
        try:
            return domain.get_batch(db, actor, batch_id)
        except GuidanceError as exc:
            if exc.status_code != 404:
                raise
    return None


def model_context(db, actor, turn, context, draft):
    saved = memory(context)
    selected = selected_batch(db, actor, turn, context)
    recent = domain.visible_batches(db, actor)[:RECORD_LIMIT]
    if selected and all(row.id != selected.id for row in recent):
        recent.append(selected)
    if draft:
        draft_view = batches.draft_view(db, draft)
        active = {
            "fields": {k: v for k, v in draft.fields.items() if k not in ("contractor_id", "material_notes")},
            "contractor": db.get(User, draft.fields["contractor_id"]).name if draft.fields.get("contractor_id") else None,
            "missing": draft_view["missing"],
            "status": draft.status,
        }
    else:
        active = None
    # Provide reference facts. Financial balances, photos, notes from saved batches,
    # account IDs, and exact confirmation tokens stay within the application.
    records = [
        {
            "id": row.id, "item": row.item, "contractor": db.get(User, row.contractor_id).name,
            "due_date": row.due_date.isoformat(),
            "issued_date": row.issued_date.isoformat() if row.issued_date else None,
            "acknowledged": row.acknowledgement == "acknowledged",
        }
        for row in recent
    ]
    selected_photo = None
    if selected and turn.selected_photo:
        try:
            selected_photo = evidence.get(db, actor, selected, turn.selected_photo).id
        except GuidanceError as exc:
            if exc.status_code != 404:
                raise
    question = saved.get("question")
    if not question and active and active["missing"]:
        question = QUESTIONS[active["missing"][0]]["text"]
    exact = context.batch_review or {}
    review = {
        **{key: exact[key] for key in ("module", "action", "kind", "batch_id") if key in exact},
        "terms": {k: v for k, v in (exact.get("payload") or {}).items()
                  if k in ("accepted", "rework", "rejected", "disputed", "amount_paise")},
    } if exact else None
    return {
        "transcript": turn.text,
        "local_date": datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat(),
        "role": actor.role,
        "permitted_tools": sorted(allowed_tools(actor.role)),
        "previous_question": question,
        "recent_turns": saved.get("turns", []),
        "active_draft": active,
        "pending_proposal": {k: v for k, v in (saved.get("pending") or {}).items() if k not in ("notes", "material_notes", "findings", "reference")},
        "ready_for_confirmation": bool(context.batch_review or (draft and draft.status == "ready")),
        "current_review": review,
        "approval_interrupted": bool(saved.get("blocked_review") or saved.get("blocked_draft")),
        "unfinished_tool": (saved.get("parked") or {}).get("pending", {}).get("tool"),
        "preferred_language": turn.reply_language,
        "previous_reports": saved.get("reports"),
        "previous_answer_tool": (saved.get("previous_read") or {}).get("tool"),
        "previous_answer_topic": (saved.get("previous_read") or {}).get("help_topic"),
        "tour_choices": assistance.ROLE_SCREENS[actor.role],
        "tour_remaining": saved.get("tour", []),
        "tour_sections": {key: assistance.SCREENS[key][0] for key in assistance.ROLE_SCREENS[actor.role]},
        "public_product_facts": {
            key: wording[0] for key, wording in assistance.HELP.items()
            if key != "issue" or actor.role == "worker"
        },
        "selected_batch": selected.id if selected else None,
        "selected_photo": selected_photo,
        "authorized_recent_batches_newest_first": records,
        "available_contractors": [p.name for p in list_parties(db)] if actor.role == "worker" else [],
    }


def merge_followup(proposal, context):
    pending = memory(context).get("pending") or {}
    if proposal.tool == "explain_previous":
        previous = memory(context).get("previous_read") or {}
        if previous.get("tool") in REPEATABLE_READS:
            return Proposal.model_validate({
                **previous,
                "explanation": proposal.explanation or "plain",
                "detected_language": proposal.detected_language,
                "public_answer": proposal.public_answer,
            })
    if pending.get("tool") == proposal.tool and not proposal.new_draft:
        return Proposal.model_validate({
            **pending,
            **proposal.model_dump(exclude_unset=True, exclude_none=True, exclude={"question"}),
            "question": proposal.question,
        })
    review = context.batch_review or {}
    if (
        proposal.tool in SETTLEMENT_FIELDS and review.get("module") == "settlement"
        and review.get("action") == proposal.tool and proposal.batch_ref in (None, review["batch_id"])
    ):
        fields = {key: value for key, value in review["payload"].items() if key in SETTLEMENT_FIELDS[proposal.tool]}
        return Proposal.model_validate({
            "batch_ref": review["batch_id"], **fields,
            **proposal.model_dump(exclude_unset=True, exclude_none=True),
        })
    return proposal


def pending_args(proposal):
    return proposal.model_dump(mode="json", exclude_defaults=True, exclude_none=True, exclude={"question"} | LOCAL_FIELDS)


def issue_fields(db, actor, proposal):
    args = pending_args(proposal)
    fields = {key: args[key] for key in ISSUE_FIELDS if key in args}
    question = proposal.question
    if proposal.reuse or proposal.rate_change_paise is not None:
        if not proposal.source_batch:
            question = question or "batch"
        else:
            source = domain.get_batch(db, actor, proposal.source_batch)
            for key in proposal.reuse:
                if key == "contractor":
                    fields["contractor_id"] = source.contractor_id
                else:
                    fields.setdefault(key, getattr(source, key))
            if proposal.rate_change_paise is not None and "rate_paise" not in fields:
                fields["rate_paise"] = source.rate_paise + proposal.rate_change_paise
    if proposal.contractor:
        matches = [p for p in list_parties(db) if p.name.casefold() == proposal.contractor.casefold()]
        if len(matches) == 1:
            fields["contractor_id"] = matches[0].id
        else:
            question = question or "contractor"
    return fields, question


def handle(db, actor, context, turn, proposal):
    tool = proposal.tool
    if tool == "end_session":
        return batch_review.response(guide("Okay, I’ll stop listening now.", "ठीक है, अब मैं सुनना बंद करती हूँ।"), end_voice_session=True, _tour=[])
    if tool in ("help", "guide_tour") and not proposal.question:
        return assistance.read_help(actor, proposal, memory(context))
    if tool == "explain_previous":
        return batch_review.response(guide("What would you like me to explain?", "कौन सी बात समझाऊँ?"))
    selected = selected_batch(db, actor, turn, context)
    batch_id = proposal.batch_ref or (selected.id if selected else None)
    pending = pending_args(proposal)
    if proposal.question or tool == "clarify":
        return ask(proposal.question or "intent", pending if tool != "clarify" else None)
    if tool == "history":
        return history.answer(db, actor, proposal.reports, proposal.compare, proposal.explanation) if proposal.reports else ask("history_metric", pending)
    if tool == "cancel_request":
        return batch_review.response(guide(
            "To drop the current request, say cancel in a separate turn or use the cancel button.",
            "मौजूदा अनुरोध छोड़ने के लिए अलग से रद्द कहें या रद्द करें बटन दबाएं।",
        ), _pending=memory(context).get("pending"), _question="intent")
    if tool in CLIENT_ACTIONS:
        if tool == "language" and not proposal.language:
            return ask("language", pending)
        if tool == "photo_save" and not proposal.condition:
            return ask("condition", pending)
        if tool in ("camera_open", "whatsapp_prepare") and not batch_id:
            return ask("batch", pending)
        action = {"type": tool}
        if tool in ("camera_open", "whatsapp_prepare"):
            action["batch_id"] = batch_id
        elif tool == "language":
            action["language"] = proposal.language
        elif tool == "photo_save":
            action.update(piece=proposal.piece, condition=proposal.condition, notes=proposal.notes or "")
        return client_commands.handle(db, actor, action)
    if tool == "review_payment" and not proposal.batch_ref and proposal.amount_paise is not None:
        matching = []
        for batch in domain.visible_batches(db, actor):
            review = settlement.pending(db, batch)
            if review and review.kind == "payment" and review.payload["amount_paise"] == proposal.amount_paise:
                matching.append(batch.id)
        if batch_id not in matching:
            batch_id = matching[0] if len(matching) == 1 else None
        if not matching:
            return batch_review.response(guide(
                "I couldn't find a pending contractor payment for that amount. Ask the contractor to send a proposal.",
                "उस रकम का भुगतान प्रस्ताव नहीं मिला। ठेकेदार से प्रस्ताव भेजने को कहें।",
            ))
    photo = None
    if tool == "evidence_lookup" and proposal.latest_photo:
        candidates = (
            [domain.get_batch(db, actor, proposal.batch_ref)]
            if proposal.batch_ref else domain.visible_batches(db, actor)
        )
        photos = [(p, batch.id) for batch in candidates for p in evidence.visible(db, actor, batch)]
        if not photos:
            return batch_review.response(guide("I couldn't find a photo for that work.", "उस काम की फ़ोटो नहीं मिली।"))
        photo, batch_id = max(photos, key=lambda pair: (pair[0].recorded_at, pair[0].id))
    if tool == "rejection_reason" and not batch_id:
        matches = [
            row.id for row in domain.visible_batches(db, actor)
            if (rejected := domain.projection(db, row)["outcomes"]["rejected"])
            and (proposal.rejected is None or rejected == proposal.rejected)
        ]
        if len(matches) == 1:
            batch_id = matches[0]
    if tool == "discrepancies" and not batch_id:
        batches_with_returns = domain.scope_batches(
            select(Batch.id).join(Event, Event.batch_id == Batch.id).where(Event.type == "return_confirmed"), actor,
        )
        batch_id = db.scalar(batches_with_returns.order_by(Event.created_at.desc(), Event.id).limit(1))
        if not batch_id:
            return batch_review.response(guide(
                "I found no confirmed returns to check for a pattern yet.",
                "दोहराव जाँचने के लिए अभी कोई पुष्टि वाली वापसी नहीं मिली।",
            ))
    if not batch_id:
        return ask("batch", pending)
    pending["batch_ref"] = batch_id
    if tool in BATCH_ACTIONS:
        return batch_review.propose(db, actor, context, batch_id, BATCH_ACTIONS[tool])
    if tool in ("review_return", "review_payment"):
        return settlement.prepare(
            db, actor, context, batch_id, "review", {}, kind=tool.removeprefix("review_"),
            reported_amount=proposal.amount_paise if tool == "review_payment" else None,
        )
    if tool in SETTLEMENT_FIELDS:
        fields = {key: pending[key] for key in SETTLEMENT_FIELDS[tool] if key in pending}
        if tool == "payment":
            for field, question in (("amount_paise", "amount"), ("reference", "reference")):
                if field not in fields:
                    return ask(question, pending)
        else:
            if "accepted" not in fields:
                return ask("accepted", pending)
            if any(fields.get(key) for key in ("rejected", "rework", "disputed")) and not fields.get("reason"):
                return ask("reason", pending)
        return settlement.prepare(db, actor, context, batch_id, tool, fields)

    batch = domain.get_batch(db, actor, batch_id)
    row = domain.batch_view(db, batch)
    if tool in ("balance", "timeline", "receipt"):
        panel = "settlement" if tool == "balance" else tool
        guidance = (
            settlement.receipt(db, actor, batch_id)["guidance"] if tool == "receipt"
            else settlement.timeline_guidance(db, actor, row) if tool == "timeline" and not proposal.explanation
            else settlement.financial_guidance(row, panel)
        )
        return batch_review.response(guidance, batch=row, panel=panel)
    if tool == "rejection_reason":
        return batch_review.response(settlement.rejection_guidance(db, actor, batch_id), batch=row, panel="timeline")
    if tool == "discrepancies":
        return batch_review.response(
            evidence_analysis.guidance(evidence_analysis.data(db, actor, batch_id)),
            batch=row, panel="discrepancies",
        )
    if tool == "private_review":
        return evidence_analysis.prepare(db, actor, context, batch_id, proposal.piece)
    if tool == "evidence_capture":
        return batch_review.response(evidence.CAPTURE, batch=row, panel="capture")
    if tool == "evidence_label" and proposal.new_piece is None and not proposal.unlabelled:
        return ask("label", pending)
    photo_id = proposal.photo_id or (turn.selected_photo if batch_id == turn.selected_batch else None)
    if not photo and photo_id:
        photo = evidence.get(db, actor, batch, photo_id)
    elif not photo and proposal.piece is not None:
        from .evidence_commands import choose_evidence

        photo = choose_evidence(db, actor, batch, str(proposal.piece))
    if tool == "evidence_lookup":
        photos = [photo] if photo else evidence.visible(db, actor, batch)
        if not photos:
            guidance = guide("I found no photos available to you for this batch.", "इस बैच में आपको दिखने वाली कोई फ़ोटो नहीं मिली।")
        else:
            shared = sum(row.visibility == "shared" for row in photos)
            acknowledged = sum(row.visibility == "acknowledged" for row in photos)
            hidden = sum(row.visibility == "private" for row in photos)
            parts = {
                "en": f"I found {len(photos)} recorded photos. The contractor acknowledged {acknowledged}. {shared} are shared and waiting for acknowledgement.",
                "hi": f"{len(photos)} फ़ोटो दर्ज मिलीं। ठेकेदार ने {acknowledged} की पुष्टि की है। {shared} साझा हैं और उनकी पुष्टि बाकी है।",
            }
            if hidden:
                parts["en"] += f" {hidden} are still private."
                parts["hi"] += f" {hidden} फ़ोटो अभी निजी हैं।"
            title = ("I checked the photo acknowledgement.", "मैंने फ़ोटो की पुष्टि देखी।") if proposal.evidence_ack_status else (
                "There’s a photo record for this work.", "इस काम की फ़ोटो दर्ज है।",
            )
            guidance = guide(*title, details=parts)
        return batch_review.response(
            guidance, batch=row, panel="evidence",
            **({"evidence": evidence.view(photo)} if photo else {}),
        )
    if not photo:
        return ask("photo", pending)
    return evidence.prepare(db, actor, context, batch_id, photo.id, EVIDENCE_ACTIONS[tool], piece=proposal.new_piece)


def record_turn(context, turn, result, active, intent, proposal=None):
    saved = memory(context)
    guidance = result.get("guidance") or {}
    question = result.pop("_question", None)
    pending = result.pop("_pending", None)
    tour = result.pop("_tour", saved.get("tour", []))
    result.pop("_help_scope", None)
    if intent == "control":
        question = saved.get("question")
        pending = saved.get("pending")
    elif question:
        question = guidance.get("text")
    draft = result.get("draft") or {}
    review = result.get("review") or {}
    if not question and intent == "issue" and draft.get("missing"):
        question = guidance.get("text")
    # Remember whether the exact visible review was the subject of the last
    # question. A manual review with a new ID or version has its own readback.
    exact_draft = [active.id, active.version] if active else None
    blocked_review = saved.get("blocked_review")
    blocked_draft = saved.get("blocked_draft")
    if review:
        blocked_review = None
    elif intent != "control":
        blocked_review = (context.batch_review or {}).get("id")
    if result.get("confirmation_required") and draft.get("status") == "ready":
        blocked_draft = None
    elif intent != "control":
        blocked_draft = exact_draft if active and active.status == "ready" else None
    parked = saved.get("parked")
    if intent not in ("control", "resume", "cancel") and saved.get("pending"):
        old = saved["pending"]
        if old["tool"] not in ("history", "clarify") and (not proposal or proposal.tool != old["tool"]):
            parked = {"pending": old, "question_key": saved.get("question_key")}
    if intent in ("resume", "cancel"):
        parked = None
    context.voice_context = {
        "tour": tour,
        "previous_read": (
            {**proposal.model_dump(mode="json", exclude_defaults=True, exclude_none=True, exclude={"tour", "tour_step", "detected_language", "explanation"} | LOCAL_FIELDS),
             **({"batch_ref": result["batch"]["id"]} if result.get("batch") else {})}
            if proposal and proposal.tool in REPEATABLE_READS and not question and not proposal.tour and not proposal.tour_step
            else saved.get("previous_read")
        ),
        "language": (result.get("conversation") or {}).get("language") or saved.get("language"),
        "batch": (result.get("batch") or {}).get("id") or turn.selected_batch or saved.get("batch"),
        "question": question,
        "question_key": saved.get("question_key") if intent == "control" else (result.get("conversation") or {}).get("clarification"),
        "pending": pending,
        "parked": parked,
        "blocked_review": blocked_review,
        "blocked_draft": blocked_draft,
        "reports": (
            [item.model_dump(mode="json", exclude_none=True) for item in proposal.reports]
            if result.get("history") and proposal else saved.get("reports")
        ),
        "turns": [*saved.get("turns", []), {
            "user": (
                f"[{proposal.tool} request]" if proposal and (
                    proposal.notes or proposal.material_notes or proposal.reference or proposal.findings
                ) else turn.text[:500]
            ), "agent": (guidance.get("text") or {}).get("en"),
        }][-HISTORY_LIMIT:],
    }
