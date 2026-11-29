from typing import Any, TypedDict
from fastapi import HTTPException
from langgraph.graph import END, START, StateGraph
from sqlalchemy import select
from .. import batches, domain
from ..models import Conversation, User
from .parser import parse, normalize
from .llm import extract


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
    active = state.get("active")
    missing = (
        batches.draft_view(state["runtime"]["db"], active)["missing"] if active else []
    )
    parsed = parse(turn.text, missing[0] if missing else None)
    # Approval is lexical and explicit; model output can propose fields only.
    extra, unavailable = (None, False)
    if parsed["intent"] in ["unknown", "issue"]:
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
            raise HTTPException(
                409, "Select the current draft and version before correcting it."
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
    draft = batches.draft_view(state["runtime"]["db"], state["active"])
    return {
        "result": {
            "draft": draft,
            "response_text": batches.QUESTIONS[state["missing"][0]],
        }
    }


def readback(state):
    draft = batches.draft_view(state["runtime"]["db"], state["active"])
    return {"result": {"draft": draft, "response_text": draft["readback"]}}


def wait_confirmation(state):
    if state["intent"] in ["confirm", "deny", "cancel"]:
        turn, active = state["runtime"]["turn"], state.get("active")
        if (
            not active
            or not turn.draft_id
            or turn.draft_id != active.id
            or turn.expected_version is None
        ):
            raise HTTPException(
                409, "There is no matching draft to confirm. Review a draft first."
            )
    return {}


def execute(state):
    db, actor, turn = (state["runtime"][k] for k in ["db", "actor", "turn"])
    decision = {"confirm": "yes", "deny": "no", "cancel": "cancel"}[state["intent"]]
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
        return {
            "result": {
                "batch": row,
                "response_text": f"{ref}: {row['quantity']} {row['item']}, rate {row['rate_paise']//100}.{row['rate_paise']%100:02} rupees. Potential value is separate from confirmed wages.",
            }
        }
    view = domain.dashboard(db, actor)
    totals = view["totals"]
    return {
        "result": {
            "response_text": f"You have {len(view['batches'])} visible batches. Confirmed payable {totals['payable_paise']//100}.{totals['payable_paise']%100:02} rupees; received {totals['received_paise']//100}.{totals['received_paise']%100:02}; outstanding {totals['balance_paise']//100}.{totals['balance_paise']%100:02} rupees. Potential is not earned wages."
        }
    }


def respond(state):
    result = dict(state.get("result") or {})
    if not result:
        result["response_text"] = state["parsed"].get(
            "error",
            "Try: Aslam gave 25 blouse, rate 80 rupees, Friday. Or use the New batch form. Returns, payments and evidence are Pending.",
        )
    if state.get("active") and "draft" not in result:
        result["draft"] = batches.draft_view(state["runtime"]["db"], state["active"])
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
workflow.add_edge("respond", END)
graph = workflow.compile()


def process_turn(db, actor, turn):
    return graph.invoke({"runtime": {"db": db, "actor": actor, "turn": turn}})["result"]
