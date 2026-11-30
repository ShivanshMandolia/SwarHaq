import re
from datetime import datetime
from zoneinfo import ZoneInfo
from typing import Any, TypedDict
from langgraph.graph import END, START, StateGraph
from .. import batch_review, batches, domain, evidence, evidence_analysis, settlement
from ..models import Conversation
from ..schemas import HistoryFilter
from ..guidance import GuidanceError, amount, guide, navigation_guidance
from .parser import explicit_decision, parse, normalize
from . import assistance, client_commands, conversation, date_input, evidence_commands, llm, reply, settlement_commands
from .intent import Proposal, allowed_tools


REVIEW_MODULES = {
    "settlement": settlement,
    "evidence": evidence,
    "review_draft": evidence_analysis,
}


def review_module(review):
    return REVIEW_MODULES.get((review or {}).get("module"), batch_review)


class State(TypedDict, total=False):
    runtime: dict[str, Any]
    active: Any
    conversation: Any
    intent: str
    fields: dict
    parsed: dict
    missing: list[str]
    provider_status: str
    proposal: Proposal
    new_draft: bool
    question: str | None
    result: dict


def load_context(state):
    db, actor, turn = (state["runtime"][k] for k in ["db", "actor", "turn"])
    context = db.get(Conversation, (actor.id, turn.thread_id))
    if context is None:
        context = Conversation(actor_id=actor.id, thread_id=turn.thread_id)
        db.add(context)
    draft = batches.get_draft(db, actor, context.draft_id) if context.draft_id else None
    if draft and draft.status in ["committed", "cancelled"]:
        draft = None
    return {"conversation": context, "active": draft}


def interpret(state):
    db, actor, turn = (state["runtime"][k] for k in ("db", "actor", "turn"))
    context, active = state["conversation"], state.get("active")
    if turn.tour_control:
        return {"parsed": {}, "intent": "proposal", "proposal": Proposal(tool="guide_tour", tour_step=turn.tour_control), "provider_status": "explicit"}
    if turn.history_filter:
        return {"parsed": {}, "intent": "proposal", "proposal": Proposal(tool="history", reports=[turn.history_filter]), "provider_status": "explicit"}
    if turn.batch_control:
        proposal = Proposal.model_validate(turn.batch_control.model_dump())
        if proposal.tool not in allowed_tools(actor.role):
            raise GuidanceError(403, "That action isn't available for your account.", "यह काम आपके खाते से नहीं हो सकता।")
        return {"parsed": {}, "intent": "proposal", "proposal": proposal, "provider_status": "explicit"}
    if turn.explicit_decision:
        decision = explicit_decision(turn.text)
        if not decision:
            raise GuidanceError(422, "Choose Confirm, Decline or Cancel.", "पुष्टि, अस्वीकार या रद्द में से चुनें।")
        return {"parsed": {}, "intent": decision, "fields": {}, "provider_status": "explicit"}

    config = llm.configuration()
    saved = conversation.memory(context)
    bare_decision = explicit_decision(turn.text)
    pending = saved.get("pending") or {}
    if (
        bare_decision == "confirm" and pending.get("tool") == "history" and pending.get("reports")
        and saved.get("question_key") == "history_date"
    ):
        return {"parsed": {}, "intent": "proposal", "proposal": Proposal.model_validate(pending), "provider_status": "explicit"}
    current_review = (context.batch_review or {}).get("id")
    final_review = bool(current_review and turn.review_id == current_review)
    ready_draft = bool(active and active.status == "ready" and turn.draft_id == active.id)
    if bare_decision and (final_review or ready_draft or turn.reply_language is None and not turn.voice_input):
        return {"parsed": {}, "intent": bare_decision, "fields": {}, "provider_status": "explicit"}
    details_request = client_commands.parse_command(turn.text)
    if details_request and details_request["type"] == "read_details":
        return {"parsed": details_request, "intent": "control", "provider_status": "explicit"}
    local_tour = assistance.local_tour(turn.text, bool(saved.get("tour")))
    if local_tour and local_tour.tour_step:
        return {"parsed": {}, "intent": "proposal", "proposal": local_tour, "provider_status": "explicit"}
    if config == "configured":
        proposal, status = llm.interpret(conversation.model_context(db, actor, turn, context, active))
        if proposal:
            if local_tour and (proposal.tool != "guide_tour" or proposal.tour_step or proposal.question):
                proposal = local_tour
            proposal = conversation.merge_followup(proposal, context)
            proposal = check_report_date(proposal, turn.text)
            if (
                proposal.tool in ("query", "balance", "timeline", "receipt")
                and not proposal.batch_ref
                and proposal.question in (None, "batch")
            ):
                # Recover one literal ID for the normal authorized read path.
                references = set(re.findall(r"\b[A-Z][A-Z0-9-]*\d[A-Z0-9-]*\b", turn.text.upper()))
                if len(references) == 1 and len(batch_ref := references.pop()) <= 32:
                    proposal = proposal.model_copy(update={"batch_ref": batch_ref, "question": None})
            if proposal.tool not in allowed_tools(actor.role):
                return {
                    "intent": "unknown", "parsed": {}, "provider_status": status,
                    "result": batch_review.response(guide(
                        "That action isn't available for your account. What would you like to check?",
                        "यह काम आपके खाते से नहीं हो सकता। आप क्या देखना चाहेंगे?",
                    )),
                }
            intent = {
                "issue": "issue", "query": "query", "list_work": "query", "navigate": "navigate",
                "replay": "control", "read_details": "control", "language": "control",
                "resume": "resume",
            }.get(proposal.tool, "proposal")
            if proposal.tool == "decision":
                mixed = re.search(r"\b(but|lekin|magar|maybe|shayad)\b|लेकिन|मगर|शायद", turn.text.casefold())
                intent = {
                    "approve": "confirm", "refuse": "deny", "cancel": "cancel",
                    "pause": "pause", "uncertain": "pause",
                }.get(proposal.decision, "pause")
                if intent == "confirm" and mixed:
                    intent = "pause"
            section = "work" if proposal.tool == "list_work" else proposal.section
            if proposal.question and intent != "issue":
                intent = "proposal"
            return {
                "parsed": {"section": section, "batch_ref": proposal.batch_ref, "contractor": proposal.contractor},
                "intent": intent,
                "proposal": proposal,
                "provider_status": status,
                "new_draft": proposal.new_draft,
            }
    else:
        status = config
    if bare_decision:
        return {"parsed": {}, "intent": bare_decision, "fields": {}, "provider_status": status}
    if local_tour:
        return {"parsed": {}, "intent": "proposal", "proposal": local_tour, "provider_status": status}
    bare = normalize(turn.text).strip(" .!?।")
    if bare in ("stop conversation", "stop the conversation", "bas ho gaya", "बस हो गया", "बात बंद करो"):
        return {"parsed": {}, "intent": "proposal", "proposal": Proposal(tool="end_session"), "provider_status": status}
    if bare in ("resume", "continue draft", "मसौदा फिर खोलो"):
        return {"parsed": {}, "intent": "resume", "provider_status": status}
    parsed = fallback(state)
    if config == "configured" and parsed["intent"] == "issue":
        fields = parsed["fields"]
        bound_draft = bool(active and turn.draft_id == active.id and turn.expected_version == active.version)
        complete = {"item", "quantity", "rate_paise", "due_date"}.issubset(fields)
        if not (bound_draft or complete):
            parsed = {"intent": "unknown", "parsed": {}, "fields": {}}
    return {**parsed, "provider_status": status}


def check_report_date(proposal, text):
    """A recognized date-only token must never silently produce an all-time report."""
    if proposal.tool != "history" or any(report.start or report.end or report.period for report in proposal.reports):
        return proposal
    match = re.search(r"(?<!\w)(\d{1,2})\s*(?:tareekh|tarikh|तारीख़?)\b", text.translate(date_input.DIGITS).casefold())
    if not match:
        return proposal
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    try:
        candidate = today.replace(day=int(match[1]))
    except ValueError:
        candidate = None
    first = proposal.reports[0] if proposal.reports else HistoryFilter()
    if first.metric in ("due", "pending", "active", "next_due", "remaining", "rework"):
        first = first.model_copy(update={"metric": "all"})
    reports = [first.model_copy(update={"start": candidate, "end": candidate})] if candidate else []
    return proposal.model_copy(update={"reports": reports, "question": "history_date"})


def fallback(state):
    turn = state["runtime"]["turn"]
    for module, intent in (
        (client_commands, "client_command"),
        (evidence_commands, "evidence"),
        (settlement_commands, "settlement"),
    ):
        command = module.parse_command(turn.text)
        if command:
            if intent == "client_command" and command["type"] in ("replay", "read_details", "language"):
                intent = "control"
            return {"parsed": command, "intent": intent, "fields": {}}
    active = state.get("active")
    missing = batches.draft_view(state["runtime"]["db"], active)["missing"] if active else []
    parsed = parse(turn.text, missing[0] if missing else None)
    # Only a whole-turn explicit decision may ever enter the approval path.
    intent = parsed["intent"]
    if intent in ("confirm", "deny", "cancel"):
        intent = "unknown"
    return {
        "parsed": parsed,
        "intent": intent,
        "fields": parsed["fields"],
        "new_draft": normalize(turn.text).startswith(("new batch", "another batch", "naya batch", "dusra bundle")),
    }


def resolve_references(state):
    db, actor, turn = (state["runtime"][k] for k in ("db", "actor", "turn"))
    if state["intent"] not in ("issue", "unknown") or state.get("result"):
        return {}
    proposal = state.get("proposal")
    if proposal:
        fields, question = conversation.issue_fields(db, actor, proposal)
        return {"fields": fields, "question": question}
    if state["intent"] == "unknown" and not state.get("active"):
        # A name in a question is not a request to create a draft.
        return {}
    fields = dict(state["fields"])
    text = normalize(turn.text)
    matches = [
        u for u in conversation.list_parties(db)
        if u.name.lower() in text
        or (u.name == "Aslam" and any(n in text for n in ("अस्लम", "असलम")))
    ]
    if len(matches) == 1:
        fields["contractor_id"] = matches[0].id
    return {"fields": fields, "intent": "issue" if fields else state["intent"]}


def extract_fields(state):
    db, actor, turn = (state["runtime"][k] for k in ["db", "actor", "turn"])
    if state["intent"] != "issue":
        return {}
    active = state.get("active")
    if not state["fields"] and state.get("question"):
        return {}
    if active and not state.get("new_draft"):
        if turn.draft_id != active.id or turn.expected_version is None:
            raise GuidanceError(
                409,
                "Load the current draft before correcting it.",
                "सुधार करने से पहले मौजूदा मसौदा खोलें।",
            )
        draft = batches.update_draft(
            db, actor, active.id, turn.expected_version, state["fields"]
        )
    else:
        if active:
            if turn.draft_id != active.id or turn.expected_version is None:
                raise GuidanceError(
                    409, "Load the current draft before starting another.",
                    "दूसरा मसौदा शुरू करने से पहले मौजूदा मसौदा खोलें।",
                )
            batches.decide_draft(db, actor, active.id, turn.expected_version, "cancel", turn.request_id)
        draft = batches.create_draft(db, actor, state["fields"])
        state["conversation"].draft_id = draft.id
    state["conversation"].batch_review = None
    return {"active": draft}


def validate(state):
    if state["intent"] == "issue" and state.get("active"):
        return {
            "missing": batches.draft_view(state["runtime"]["db"], state["active"])[
                "missing"
            ]
        }
    return {"missing": []}


def clarify(state):
    if state.get("question"):
        return {"result": conversation.ask(state["question"], conversation.pending_args(state["proposal"]))}
    return readback(state)


def readback(state):
    draft = batches.draft_view(state["runtime"]["db"], state["active"])
    return {"result": {**batches.draft_response(draft), "review": None}}


def resume(state):
    db, actor, turn = (state["runtime"][k] for k in ("db", "actor", "turn"))
    current = state["conversation"].batch_review
    if current:
        return {"result": review_module(current).recover(db, actor, current)}
    active = state.get("active")
    if active:
        if active.status == "paused" and turn.draft_id == active.id and turn.expected_version == active.version:
            active = batches.update_draft(db, actor, active.id, active.version, {})
        return {"active": active, **readback({**state, "active": active})}
    parked = conversation.memory(state["conversation"]).get("parked")
    if parked and parked.get("question_key") in conversation.CLARIFICATIONS:
        return {"result": conversation.ask(parked["question_key"], parked["pending"])}
    return {"result": batch_review.response(guide("There’s no unfinished operation. What would you like to do?", "कोई अधूरा काम नहीं है। आप क्या करना चाहेंगे?"))}


def pause(state):
    return {"result": batch_review.response(guide(
        "I’ll wait. You can tell me what to change or ask me to review the proposal again.",
        "मैं रुकती हूँ। बताइए क्या बदलना है, या प्रस्ताव फिर से सुनाने को कहिए।",
    ))}


def wait_confirmation(state):
    if state["intent"] not in ("confirm", "deny", "cancel"):
        return {}
    turn, active = state["runtime"]["turn"], state.get("active")
    context = state["conversation"]
    saved = conversation.memory(context)
    current_review = (context.batch_review or {}).get("id")
    draft_match = active and turn.draft_id == active.id and turn.expected_version is not None
    if draft_match and not current_review and not turn.auto_submitted and turn.expected_version != active.version:
        batches.get_draft(state["runtime"]["db"], state["runtime"]["actor"], active.id, turn.expected_version)
    if saved.get("pending") and state["intent"] == "cancel" and not turn.explicit_decision and not turn.auto_submitted:
        return {
            "intent": "unknown",
            "result": batch_review.response(guide(
                "Okay, I dropped that request. What would you like to do next?",
                "ठीक है, वह अनुरोध छोड़ दिया। अब आप क्या करना चाहेंगे?",
            )),
        }
    bare_answer = not turn.explicit_decision and state["intent"] in ("confirm", "deny")
    if current_review:
        clarification_open = saved.get("blocked_review") == current_review
    elif active:
        clarification_open = draft_match and active.status != "paused" and saved.get("blocked_draft") == [active.id, active.version]
    else:
        clarification_open = bool(saved.get("question"))
    if (turn.auto_submitted and not turn.voice_input) or (bare_answer and clarification_open and saved.get("question")):
        guidance = saved.get("question")
        if guidance:
            result = batch_review.response(guide(guidance["en"], guidance["hi"]))
        else:
            result = batch_review.response(guide(
                "When you're ready, review the details and use the separate confirmation.",
                "तैयार होने पर विवरण जाँचें और अलग से पुष्टि करें।",
            ))
        return {"intent": "control", "result": result}
    if bare_answer and clarification_open and (turn.reply_language or turn.voice_input):
        return {"intent": "resume", **resume(state)}
    if state["intent"] == "confirm" and turn.voice_input and not turn.heard_review and not turn.explicit_decision:
        preview = resume(state)
        preview["result"]["readback_required"] = True
        return {"intent": "resume", **preview}
    if not (turn.review_id or current_review or draft_match):
        raise GuidanceError(
            409, "There is no matching draft to confirm. Review a draft first.",
            "पुष्टि के लिए यह मसौदा नहीं मिला। पहले मौजूदा मसौदा जाँचें।",
        )
    if current_review:
        result_target = turn.review_id
        if result_target != current_review:
            raise GuidanceError(409, "Open the current review before deciding.", "फैसला करने से पहले मौजूदा समीक्षा खोलें।")
    return {}


def execute(state):
    db, actor, turn = (state["runtime"][k] for k in ["db", "actor", "turn"])
    decision = {"confirm": "yes", "deny": "no", "cancel": "cancel"}[state["intent"]]
    context = state["conversation"]
    if turn.review_id or context.batch_review:
        module = review_module(context.batch_review)
        return {
            "result": module.decide(
                db, actor, context, turn.review_id, decision, turn.request_id
            )
        }
    return {
        "result": batches.decide_draft(
            db, actor, turn.draft_id, turn.expected_version, decision, turn.request_id
        )
    }


def query(state):
    db, actor = state["runtime"]["db"], state["runtime"]["actor"]
    ref = state["parsed"].get("batch_ref")
    if ref:
        row = domain.batch_view(db, domain.get_batch(db, actor, ref))
        details = {
            "en": f"Batch {ref} has {row['quantity']} pieces of {row['item']}. Each piece pays {amount(row['rate_paise'], 'en')}. The work is due on {row['due_date']}. The confirmed amount still due is {amount(row['balance_paise'], 'en')}.",
            "hi": f"बैच {ref} में {row['item']} के {row['quantity']} पीस हैं। हर पीस की दर {amount(row['rate_paise'], 'hi')} है। काम {row['due_date']} तक देना है। पक्की मज़दूरी में से {amount(row['balance_paise'], 'hi')} मिलने बाकी हैं।",
        }
        guidance = guide(
            "I’ve opened the batch summary.",
            "मैंने बैच का सारांश खोल दिया है।",
            details=details,
        )
        return {
            "result": {
                "batch": row,
                "response_text": details["en"],
                "guidance": guidance,
            }
        }
    view = domain.dashboard(db, actor)
    if state["parsed"].get("section") == "work":
        rows = view["batches"]
        contractor = state["parsed"].get("contractor")
        if contractor:
            rows = [row for row in rows if row["contractor"].casefold() == contractor.casefold()]
        guidance = guide(
            "I’ve opened your work list.",
            "मैंने आपके काम की सूची खोल दी है।",
            details={
                "en": (
                    (
                        f"{len(rows)} visible batches. Latest IDs: "
                        + ", ".join(row["id"] for row in rows[:10])
                        + "."
                    )
                    if rows
                    else "No batches are available."
                ),
                "hi": (
                    (
                        f"{len(rows)} बैच हैं। हाल के बैच नंबर: "
                        + ", ".join(row["id"] for row in rows[:10])
                        + "।"
                    )
                    if rows
                    else "कोई बैच उपलब्ध नहीं है।"
                ),
            },
        )
        return {
            "result": {
                "navigation": "work",
                "response_text": guidance["text"]["en"],
                "guidance": guidance,
            }
        }
    totals = view["totals"]
    payable, received, balance = (
        totals[key] for key in ["payable_paise", "received_paise", "balance_paise"]
    )
    details = {
        "en": f"Across {len(view['batches'])} batches, the confirmed wages total {amount(payable, 'en')}. Workers have received {amount(received, 'en')}, with {amount(balance, 'en')} in outstanding confirmed wages.",
        "hi": f"इन {len(view['batches'])} बैचों में कुल {amount(payable, 'hi')} की मज़दूरी पक्की हो चुकी है। कामगारों को {amount(received, 'hi')} मिल चुके हैं। {amount(balance, 'hi')} मिलने बाकी हैं।",
    }
    guidance = guide(
        "Your confirmed wage totals are ready.",
        "आपकी पुष्टि हुई मज़दूरी का हिसाब तैयार है।",
        details=details,
    )
    return {
        "result": {
            "response_text": details["en"],
            "guidance": guidance,
            "navigation": state["parsed"].get("section") or "money",
        }
    }


def navigate(state):
    section = state["parsed"]["section"]
    if not section:
        return {"result": conversation.ask("intent")}
    guidance = navigation_guidance(state["runtime"]["actor"].role, section)
    return {
        "result": {
            "navigation": section,
            "response_text": guidance["text"]["en"],
            "guidance": guidance,
        }
    }


def review_batch(state):
    parsed = state["parsed"]
    db, actor = (state["runtime"][key] for key in ["db", "actor"])
    return {
        "result": batch_review.propose(
            db, actor, state["conversation"], parsed["batch_ref"], parsed["action"]
        )
    }


def settlement_turn(state):
    db, actor = (state["runtime"][key] for key in ("db", "actor"))
    return {
        "result": settlement_commands.handle(
            db, actor, state["conversation"], state["parsed"]
        )
    }


def evidence_turn(state):
    db, actor = (state["runtime"][key] for key in ("db", "actor"))
    return {
        "result": evidence_commands.handle(
            db, actor, state["conversation"], state["parsed"]
        )
    }


def client_turn(state):
    db, actor = (state["runtime"][key] for key in ("db", "actor"))
    if state.get("proposal"):
        return proposal_turn(state)
    return {"result": client_commands.handle(db, actor, state["parsed"])}


def proposal_turn(state):
    db, actor, turn = (state["runtime"][key] for key in ("db", "actor", "turn"))
    return {"result": conversation.handle(db, actor, state["conversation"], turn, state["proposal"])}


def respond(state):
    result = dict(state.get("result") or {})
    active = state.get("active")
    if not result and active and state["intent"] == "unknown" and state["provider_status"] in ("disabled", "missing_key"):
        draft = batches.draft_view(state["runtime"]["db"], active)
        if draft["missing"]:
            result = batches.draft_response(draft)
    if not result:
        unavailable = state["provider_status"] not in ("active", "explicit", "missing_key", "disabled")
        fallback_words = (
            "I couldn’t reach the language assistant for that question. Try asking again in a moment. Basic ledger commands are still available.",
            "इस सवाल का जवाब देने के लिए भाषा सहायक अभी उपलब्ध नहीं है। थोड़ी देर में फिर पूछिए। खाते के सामान्य काम अभी भी कर सकते हैं।",
        ) if unavailable else (
            "I didn’t catch what you wanted to know. Are you asking about your work, wages, photos, or how to use SwarHaq?",
            "मैं समझ नहीं पाई कि आप क्या जानना चाहते हैं। काम, मज़दूरी, फ़ोटो या स्वर हक़ चलाने के बारे में पूछ रहे हैं?",
        )
        guidance = guide(
            state["parsed"].get("error", fallback_words[0]),
            state["parsed"].get("error_hi", fallback_words[1]),
        )
        result = {"response_text": guidance["text"]["en"], "guidance": guidance}
    updated_draft = result.get("draft") or {}
    result["confirmation_required"] = bool(
        result.get("review") or (
            updated_draft.get("status") == "ready"
            and state["intent"] in ("issue", "resume") and not result.get("_question")
        )
    )
    if active and "draft" not in result:
        result["draft"] = batches.draft_view(state["runtime"]["db"], active)
    status = state["provider_status"]
    result["ai_status"] = status
    result["interpretation"] = (
        "Gemini structured interpretation" if status == "active"
        else "Explicit decision" if status == "explicit"
        else "Deterministic fallback" if status in ("disabled", "missing_key")
        else "AI unavailable; supported parser used"
    )
    if result.get("guidance"):
        result["conversation"] = reply.render(state, result)
    conversation.record_turn(state["conversation"], state["runtime"]["turn"], result, active, state["intent"], state.get("proposal"))
    return {"result": result}


def route(state):
    return {
        "issue": "extract_fields",
        "confirm": "wait_confirmation",
        "deny": "wait_confirmation",
        "cancel": "wait_confirmation",
        "query": "query",
        "navigate": "navigate",
        "pause": "pause",
        "resume": "resume",
        "review_batch": "review_batch",
        "settlement": "settlement",
        "evidence": "evidence",
        "client_command": "client_command",
        "control": "client_command",
        "proposal": "dispatch_proposal",
    }.get(state["intent"], "respond")


workflow = StateGraph(State)
for name, node in [
    ("load_context", load_context),
    ("interpret", interpret),
    ("resolve_references", resolve_references),
    ("extract_fields", extract_fields),
    ("validate", validate),
    ("clarify", clarify),
    ("readback", readback),
    ("wait_confirmation", wait_confirmation),
    ("execute", execute),
    ("query", query),
    ("navigate", navigate),
    ("pause", pause),
    ("resume", resume),
    ("review_batch", review_batch),
    ("settlement", settlement_turn),
    ("evidence", evidence_turn),
    ("client_command", client_turn),
    ("dispatch_proposal", proposal_turn),
    ("respond", respond),
]:
    workflow.add_node(name, node)
workflow.add_edge(START, "load_context")
workflow.add_edge("load_context", "interpret")
workflow.add_edge("interpret", "resolve_references")
workflow.add_conditional_edges("resolve_references", route)
workflow.add_edge("extract_fields", "validate")
workflow.add_conditional_edges(
    "validate", lambda s: "clarify" if s["missing"] or s.get("question") else "readback"
)
workflow.add_edge("clarify", "respond")
workflow.add_edge("readback", "wait_confirmation")
workflow.add_conditional_edges(
    "wait_confirmation",
    lambda s: "execute" if s["intent"] in ["confirm", "deny", "cancel"] else "respond",
)
workflow.add_edge("execute", "respond")
workflow.add_edge("query", "respond")
workflow.add_edge("navigate", "respond")
workflow.add_edge("pause", "respond")
workflow.add_edge("resume", "respond")
workflow.add_edge("review_batch", "respond")
workflow.add_edge("settlement", "respond")
workflow.add_edge("evidence", "respond")
workflow.add_edge("client_command", "respond")
workflow.add_edge("dispatch_proposal", "respond")
workflow.add_edge("respond", END)
graph = workflow.compile()


def process_turn(db, actor, turn):
    return graph.invoke({"runtime": {"db": db, "actor": actor, "turn": turn}})["result"]
