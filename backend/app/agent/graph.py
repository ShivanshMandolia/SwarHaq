from typing import Any, TypedDict
from langgraph.graph import END, START, StateGraph
from sqlalchemy import select
from .. import batch_review, batches, domain, evidence, evidence_analysis, settlement
from ..models import Conversation, User
from ..guidance import GuidanceError, amount, guide, navigation_guidance
from .parser import parse, normalize
from .llm import extract
from . import client_commands, evidence_commands, settlement_commands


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
    ai_unavailable: bool
    contractor_name: str | None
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
    turn = state["runtime"]["turn"]
    client_command = client_commands.parse_command(turn.text)
    if client_command:
        return {"parsed": client_command, "intent": "client_command", "fields": {}}
    evidence_command = evidence_commands.parse_command(turn.text)
    if evidence_command:
        return {"parsed": evidence_command, "intent": "evidence", "fields": {}}
    command = settlement_commands.parse_command(turn.text)
    if command:
        return {"parsed": command, "intent": "settlement", "fields": {}}
    active = state.get("active")
    missing = (
        batches.draft_view(state["runtime"]["db"], active)["missing"] if active else []
    )
    awaiting = missing[0] if missing else None
    parsed = parse(turn.text, awaiting)
    # Approval is lexical and explicit; model output can propose fields only.
    extra, unavailable = (None, False)
    if parsed["intent"] in ["unknown", "issue"] and awaiting not in parsed["fields"]:
        if awaiting and not parsed["fields"]:
            extra, unavailable = extract(turn.text, awaiting=awaiting)
            if extra:
                extra = {
                    "fields": {
                        key: value
                        for key, value in extra["fields"].items()
                        if key == awaiting
                    },
                    "contractor_name": (
                        extra.get("contractor_name")
                        if awaiting == "contractor_id"
                        else None
                    ),
                }
        else:
            extra, unavailable = extract(turn.text)
    fields = {**(extra["fields"] if extra else {}), **parsed["fields"]}
    intent = parsed["intent"]
    if fields and intent == "unknown":
        intent = "issue"
    return {
        "parsed": parsed,
        "intent": intent,
        "fields": fields,
        "ai_unavailable": unavailable,
        "contractor_name": extra.get("contractor_name") if extra else None,
    }


def resolve_references(state):
    db, actor, turn = (state["runtime"][k] for k in ["db", "actor", "turn"])
    if state["intent"] not in ["issue", "unknown"]:
        return {}
    fields = dict(state["fields"])
    text = normalize(turn.text)
    if "contractor_id" not in fields:
        name = state.get("contractor_name")
        matches = [
            u
            for u in db.scalars(select(User).where(User.role == "contractor"))
            if (
                u.name.lower() in text
                or (u.name == "Aslam" and any(n in text for n in ["अस्लम", "असलम"]))
                or (name and u.name.casefold() == name.casefold())
            )
        ]
        if len(matches) == 1:
            fields["contractor_id"] = matches[0].id
    return {"fields": fields, "intent": "issue" if fields else state["intent"]}


def extract_fields(state):
    db, actor, turn = (state["runtime"][k] for k in ["db", "actor", "turn"])
    if state["intent"] != "issue":
        return {}
    active = state.get("active")
    is_new = normalize(turn.text).startswith(
        ("new batch", "another batch", "naya batch", "dusra bundle")
    )
    if active and not is_new:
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
            # Starting another batch explicitly abandons the uncommitted proposal.
            active.status = "cancelled"
            active.version += 1
        draft = batches.create_draft(db, actor, state["fields"])
        state["conversation"].draft_id = draft.id
    state["conversation"].batch_review = None
    return {"active": draft}


def validate(state):
    if state["intent"] == "issue":
        return {
            "missing": batches.draft_view(state["runtime"]["db"], state["active"])[
                "missing"
            ]
        }
    return {"missing": []}


def clarify(state):
    return readback(state)


def readback(state):
    draft = batches.draft_view(state["runtime"]["db"], state["active"])
    return {"result": {**batches.draft_response(draft), "review": None}}


def wait_confirmation(state):
    if state["intent"] in ["confirm", "deny", "cancel"]:
        turn, active = state["runtime"]["turn"], state.get("active")
        if turn.review_id or state["conversation"].batch_review:
            return {}
        if (
            not active
            or not turn.draft_id
            or turn.draft_id != active.id
            or turn.expected_version is None
        ):
            raise GuidanceError(
                409,
                "There is no matching draft to confirm. Review a draft first.",
                "पुष्टि के लिए यह मसौदा नहीं मिला। पहले मौजूदा मसौदा जाँचें।",
            )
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
            "en": f"Batch {ref} has {row['quantity']} pieces at {amount(row['rate_paise'], 'en')} per piece. Potential value is separate from confirmed wages.",
            "hi": f"बैच {ref} में {row['quantity']} पीस हैं। दर प्रति पीस {amount(row['rate_paise'], 'hi')} है। संभावित कमाई और पुष्टि हुई मज़दूरी अलग हैं।",
        }
        guidance = guide(
            "Batch details are open. Review the terms on screen.",
            "बैच का विवरण खुल गया है। स्क्रीन पर शर्तें जाँचें।",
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
        guidance = guide(
            "Your work list is open. Say read details aloud to hear the latest batch IDs.",
            "काम की सूची खुल गई। हाल के बैच नंबर सुनने के लिए विवरण सुनें कहें।",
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
        "en": f"You have {len(view['batches'])} visible batches. Confirmed payable: {amount(payable, 'en')}. Received: {amount(received, 'en')}. Confirmed outstanding: {amount(balance, 'en')}.",
        "hi": f"आपके पास {len(view['batches'])} बैच हैं। पुष्टि हुई मज़दूरी {amount(payable, 'hi')}। प्राप्त भुगतान {amount(received, 'hi')}। पुष्टि हुई बाकी रकम {amount(balance, 'hi')}।",
    }
    guidance = guide(
        "Your totals are ready. Use Read details aloud when you are in a private place.",
        "आपका हिसाब तैयार है। अकेले में विवरण सुनें दबाएं।",
        details=details,
    )
    return {
        "result": {
            "response_text": details["en"],
            "guidance": guidance,
            "navigation": state["parsed"].get("section", "money"),
        }
    }


def navigate(state):
    section = state["parsed"]["section"]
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
    return {"result": client_commands.handle(db, actor, state["parsed"])}


def respond(state):
    result = dict(state.get("result") or {})
    active = state.get("active")
    if not result and active and state["intent"] == "unknown":
        draft = batches.draft_view(state["runtime"]["db"], active)
        if draft["missing"]:
            result = batches.draft_response(draft)
    if not result:
        guidance = guide(
            state["parsed"].get(
                "error",
                "I did not understand. Try listing batches, say help, or choose an option in the menu.",
            ),
            state["parsed"].get(
                "error_hi", "कमांड समझ नहीं आई। बैच की सूची माँगें, मदद कहें या मेन्यू से विकल्प चुनें।"
            ),
        )
        result = {"response_text": guidance["text"]["en"], "guidance": guidance}
    if active and "draft" not in result:
        result["draft"] = batches.draft_view(state["runtime"]["db"], active)
    result["interpretation"] = (
        "AI unavailable; supported parser used"
        if state.get("ai_unavailable")
        else "Validated command workflow"
    )
    return {"result": result}


def route(state):
    return {
        "issue": "extract_fields",
        "confirm": "wait_confirmation",
        "deny": "wait_confirmation",
        "cancel": "wait_confirmation",
        "query": "query",
        "navigate": "navigate",
        "review_batch": "review_batch",
        "settlement": "settlement",
        "evidence": "evidence",
        "client_command": "client_command",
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
    ("review_batch", review_batch),
    ("settlement", settlement_turn),
    ("evidence", evidence_turn),
    ("client_command", client_turn),
    ("respond", respond),
]:
    workflow.add_node(name, node)
workflow.add_edge(START, "load_context")
workflow.add_edge("load_context", "interpret")
workflow.add_edge("interpret", "resolve_references")
workflow.add_conditional_edges("resolve_references", route)
workflow.add_edge("extract_fields", "validate")
workflow.add_conditional_edges(
    "validate", lambda s: "clarify" if s["missing"] else "readback"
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
workflow.add_edge("review_batch", "respond")
workflow.add_edge("settlement", "respond")
workflow.add_edge("evidence", "respond")
workflow.add_edge("client_command", "respond")
workflow.add_edge("respond", END)
graph = workflow.compile()


def process_turn(db, actor, turn):
    return graph.invoke({"runtime": {"db": db, "actor": actor, "turn": turn}})["result"]
