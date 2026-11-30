from datetime import date

from app.agent import llm
from app.schemas import HistoryFilter
from app.agent.intent import Proposal

from .test_agent_boundary import propose_with
from .test_phase2 import confirm, form
from .test_phase41 import turn


def test_semantic_approval_and_interrupted_date_question(clients, monkeypatch):
    worker, contractor, _, _ = clients
    day = date(2027, 1, 21)
    filters = HistoryFilter(start=day, end=day)
    proposals = {
        "Aslam sent thirty blouses": Proposal(tool="issue", contractor="Aslam", item="blouse", quantity=30, rate_paise=8000, due_date=date(2027, 2, 1)),
        "No, I'm counting twenty-five": Proposal(tool="issue", quantity=25),
        "Let's see my ledger for the twenty-first": Proposal(tool="history", reports=[filters], question="history_date"),
        "I'd like to go ahead with the work now": Proposal(tool="resume"),
        "That matches, please record it": Proposal(tool="decision", decision="approve", detected_language="en"),
        "Yes, but the rate's changed": Proposal(tool="decision", decision="approve"),
    }
    propose_with(monkeypatch, lambda ctx: (proposals[ctx["transcript"]], "active"))
    monkeypatch.setattr(llm, "generate", lambda *_a, **_k: (None, "quota"))

    def say(text, draft=None, heard_review=True):
        tokens = {"draft_id": draft["id"], "expected_version": draft["version"]} if draft else {}
        return turn(worker, text, reply_language="auto", voice_input="live", auto_submitted=True, heard_review=heard_review, **tokens)

    draft = say("Aslam sent thirty blouses").json()["draft"]
    draft = say("No, I'm counting twenty-five", draft).json()["draft"]
    clarification = say("Let's see my ledger for the twenty-first", draft).json()
    assert clarification["conversation"]["status"] == "awaiting_clarification"
    assert "2027-01-21" in clarification["guidance"]["text"]["en"]
    report = say("haanji", draft).json()
    assert report["history"][0]["start"] == "2027-01-21"
    assert worker.get("/batches/A104").status_code == 404
    preview = say("I'd like to go ahead with the work now", draft).json()
    assert preview["confirmation_required"]
    assert "2000 rupees" in preview["conversation"]["speech"]["details"]["en"]
    still_pending = say("That matches, please record it", draft, heard_review=False).json()
    assert still_pending["confirmation_required"]
    assert say("Yes, but the rate's changed", draft).json()["conversation"]["status"] == "paused"
    assert worker.get("/batches/A104").status_code == 404
    assert say("I'd like to go ahead with the work now", draft).json()["confirmation_required"]
    result = say("That matches, please record it", draft).json()
    assert result["conversation"]["status"] == "operation_completed"
    assert result["batch"]["quantity"] == 25
    assert contractor.get("/batches/A104").status_code == 404


def test_date_reports_keep_received_income_and_private_records_separate(clients, monkeypatch):
    worker, contractor, _, _ = clients
    assert confirm(worker, form(worker, alias="PRIVATE9")).status_code == 200
    proposal = Proposal(tool="history", reports=[
        HistoryFilter(metric="received", period="this_month"),
        HistoryFilter(metric="received", period="last_month"),
        HistoryFilter(metric="due", contractor="Aslam"),
    ], compare=True)
    propose_with(monkeypatch, lambda _: (proposal, "active"))
    reports = turn(contractor, "Compare what came in, and show my current dues").json()["history"]
    assert len(reports) == 3
    assert reports[0]["due_paise"] is None
    assert reports[2]["due_paise"] is not None
    assert all("PRIVATE9" not in report["batch_ids"] for report in reports)


def test_timeout_preserves_voice_approval_fallback_and_language_override(clients, monkeypatch):
    worker, _, _, _ = clients
    propose_with(monkeypatch, lambda _: (None, "timeout"))
    result = turn(worker, "Aslam 25 blouse rate 80 rupees Friday", reply_language="hi").json()
    draft = result["draft"]
    assert result["ai_status"] == "timeout"
    assert result["conversation"]["language"] == "hi"
    result = turn(worker, "ji kar dijiye", reply_language="hi", voice_input="wispr", auto_submitted=True, heard_review=True, draft_id=draft["id"], expected_version=draft["version"]).json()
    assert result["batch"]["quantity"] == 25


def test_manual_ledger_query_works_without_gemini(clients):
    worker, contractor, _, _ = clients
    assert confirm(worker, form(worker, alias="PRIVATE9")).status_code == 200
    for actor, visible in ((worker, True), (contractor, False)):
        result = turn(actor, "search", history_filter={"metric": "all"}, reply_language="en").json()
        assert result["ai_status"] == "explicit"
        assert ("PRIVATE9" in result["history"][0]["batch_ids"]) == visible


def test_isko_krdo_and_readback_controls_do_not_depend_on_gemini(clients, monkeypatch):
    worker, _, _, _ = clients
    draft = turn(worker, "Aslam 25 blouse rate 80 rupees Friday").json()["draft"]

    def unexpected(_):
        raise AssertionError("Readback and exact confirmation should be local")

    propose_with(monkeypatch, unexpected)
    context = {
        "draft_id": draft["id"], "expected_version": draft["version"], "reply_language": "hi",
        "voice_input": "live", "auto_submitted": True,
    }
    before_readback = turn(worker, "isko krdo", **context).json()
    assert before_readback["readback_required"]
    assert worker.get("/batches/A104").status_code == 404
    detail = turn(worker, "vivaran sunao", **context).json()
    assert detail["client_action"] == {"type": "read_details"}
    confirmed = turn(worker, "इसको करदो", heard_review=True, **context).json()
    assert confirmed["conversation"]["status"] == "operation_completed"
    assert confirmed["batch"]["id"] == "A104"


def test_spoken_go_ahead_cannot_approve_a_stale_version(clients):
    worker, _, _, _ = clients
    draft = turn(worker, "Aslam 25 blouse rate 80 rupees Friday").json()["draft"]
    context = {"draft_id": draft["id"], "expected_version": draft["version"]}
    turn(worker, "quantity 30", **context)
    result = turn(worker, "isko kar do", voice_input="wispr", auto_submitted=True, heard_review=True, **context)
    assert result.status_code == 409
    assert worker.get("/batches/A104").status_code == 404
