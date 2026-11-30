from datetime import date

from app.agent import llm
from app.schemas import HistoryFilter
from app.agent.intent import Proposal

from .test_agent_boundary import propose_with
from .test_phase2 import confirm, form
from .test_phase3 import acknowledged
from .test_phase4 import upload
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

    def say(text, draft=None):
        tokens = {"draft_id": draft["id"], "expected_version": draft["version"]} if draft else {}
        return turn(worker, text, reply_language="auto", voice_input="live", auto_submitted=True, **tokens)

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
    assert preview["conversation"]["speech"]["text"]["en"] == "Would you like to confirm?"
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
    assert worker.get("/batches/A104").status_code == 404
    detail = turn(worker, "vivaran sunao", **context).json()
    assert detail["client_action"] == {"type": "read_details"}
    confirmed = turn(worker, "इसको करदो", **context).json()
    assert confirmed["conversation"]["status"] == "operation_completed"
    assert confirmed["batch"]["id"] == "A104"


def test_payment_conversation_collects_fields_and_requires_two_separate_decisions(clients, monkeypatch):
    worker, contractor, _, _ = clients
    acknowledged(worker, contractor)
    returned = turn(contractor, "return A104 accepted 25").json()["review"]
    turn(contractor, "haan", review_id=returned["id"])
    accepted = turn(worker, "review return A104").json()["review"]
    turn(worker, "haan", review_id=accepted["id"])

    proposals = {
        "I handed her the money already": Proposal(tool="payment"),
        "It's for A104": Proposal(tool="payment", batch_ref="A104"),
        "Two thousand rupees in total": Proposal(tool="payment", amount_paise=200000),
        "Use Wednesday cash as the reference": Proposal(tool="payment", reference="Wednesday cash"),
        "Haan, woh paise mil gaye the": Proposal(tool="review_payment", detected_language="hi"),
    }
    propose_with(monkeypatch, lambda ctx: (proposals[ctx["transcript"]], "active"))
    for message, question in list(zip(proposals, ("batch", "amount", "reference"))):
        result = turn(contractor, message, reply_language="en").json()
        assert result["conversation"]["clarification"] == question
        assert result.get("review") is None
    proposal = turn(contractor, "Use Wednesday cash as the reference", reply_language="en").json()
    assert proposal["review"]["payment_fields"] == {"amount_paise": 200000, "reference": "Wednesday cash"}
    assert worker.get("/batches/A104").json()["settlement_pending"] is None
    result = turn(contractor, "yes", review_id=proposal["review"]["id"], voice_input="wispr", auto_submitted=True).json()
    assert result["batch"]["settlement_pending"] == "payment"
    assert result["batch"]["received_paise"] == 0
    receipt = turn(worker, "Haan, woh paise mil gaye the", reply_language="hi").json()
    assert receipt["conversation"]["speech"]["text"]["hi"] == "क्या स्क्रीन पर दिखाया गया भुगतान आपको मिला?"
    paid = turn(worker, "haanji", review_id=receipt["review"]["id"], voice_input="live", auto_submitted=True).json()["batch"]
    assert paid["received_paise"] == 200000 and paid["balance_paise"] == 0


def test_spoken_go_ahead_cannot_approve_a_stale_version(clients):
    worker, _, _, _ = clients
    draft = turn(worker, "Aslam 25 blouse rate 80 rupees Friday").json()["draft"]
    context = {"draft_id": draft["id"], "expected_version": draft["version"]}
    turn(worker, "quantity 30", **context)
    result = turn(worker, "isko kar do", voice_input="wispr", auto_submitted=True, heard_review=True, **context)
    assert result.status_code == 409
    assert worker.get("/batches/A104").status_code == 404


def test_pending_acknowledgement_questions_speak_the_live_count(clients, monkeypatch):
    worker, contractor, _, _ = clients
    assert confirm(worker, form(worker, alias="PRIVATE9")).status_code == 200
    batch = confirm(worker, form(worker, visibility="shared", alias="A104")).json()["batch"]
    propose_with(monkeypatch, lambda _: (Proposal(tool="navigate", section="pending"), "active"))

    for actor in (worker, contractor):
        result = turn(actor, "tell any left acknowledgement", reply_language="en", voice_input="wispr").json()
        assert result["history"][0]["batch_ids"] == ["A104"]
        assert "1 shared batch is waiting" in result["conversation"]["speech"]["text"]["en"]
    navigation = turn(contractor, "open acknowledgements")
    assert navigation.json()["navigation"] == "pending"
    assert "history" not in navigation.json()
    assert contractor.post("/batches/A104/acknowledge", json={
        "expected_version": batch["version"], "snapshot_hash": batch["snapshot_hash"],
        "decision": "acknowledged", "request_id": "approve-ack-count",
    }).status_code == 200
    result = turn(contractor, "any left?", screen="pending", reply_language="hi", voice_input="live").json()
    assert result["history"][0]["batch_count"] == 0
    assert "No shared batches are waiting" in result["conversation"]["speech"]["text"]["en"]
    assert "बाकी नहीं" in result["conversation"]["speech"]["text"]["hi"]


def test_screen_misroute_retries_with_read_tools_and_preserves_filters(clients, monkeypatch):
    worker, contractor, _, _ = clients
    assert confirm(worker, form(worker, alias="PRIVATE9")).status_code == 200
    batch = acknowledged(worker, contractor)

    def interpret(context):
        assert context["current_screen"] == "money"
        if context.get("read_only"):
            assert "navigate" not in context["permitted_tools"]
            assert "edit_settlement" not in context["permitted_tools"]
            return Proposal(tool="history", reports=[HistoryFilter(metric="batches", batch_ref=batch["id"])]), "active"
        return Proposal(tool="navigate", section="money"), "active"

    propose_with(monkeypatch, interpret)
    result = turn(contractor, "How many records are there for A104?", screen="money").json()
    assert result["history"][0]["batch_ids"] == ["A104"]
    assert "1 matching batch" in result["guidance"]["details"]["en"]


def test_counts_preserve_photo_visibility_and_pending_settlement_scope(clients, monkeypatch, tmp_path):
    monkeypatch.setenv("EVIDENCE_DIR", str(tmp_path / "photos"))
    worker, contractor, _, _ = clients
    batch = acknowledged(worker, contractor)
    upload(worker, batch, 4)
    review = turn(contractor, "return A104 accepted 25").json()["review"]
    turn(contractor, "haan", review_id=review["id"])

    for actor, photos in ((worker, 1), (contractor, 0)):
        assert turn(actor, "how many photos").json()["history"][0]["count"] == photos
        assert turn(actor, "how many pending returns").json()["history"][0]["batch_ids"] == ["A104"]
        assert turn(actor, "how many pending payments").json()["history"][0]["batch_count"] == 0
    assert turn(contractor, "how many workers").json()["history"][0]["count"] == 1
    assert "draft" not in turn(worker, "How many pieces did Aslam send on 21 June 2027?").json()


def test_explicit_edit_tools_require_exact_draft_and_proposal(clients, monkeypatch):
    worker, contractor, _, _ = clients
    acknowledged(worker, contractor)
    draft = turn(worker, "Aslam 25 blouse rate 80 rupees Friday batch B205").json()["draft"]
    original = turn(contractor, "return A104 accepted 19 rework 4 disputed 2 reason stains").json()["review"]
    proposals = {
        "isko tees kar dijiye": Proposal(tool="edit_draft", quantity=30, detected_language="hi"),
        "change the reason to tears": Proposal(tool="edit_settlement", reason="tears"),
    }
    def interpret(context):
        if context["transcript"] == "Please change this draft to 31 pieces":
            if context.get("edit_target") == "edit_draft":
                assert context["permitted_tools"] == ["edit_draft", "clarify"]
                return Proposal(tool="edit_draft", quantity=31), "active"
            return Proposal(tool="decision", decision="approve"), "active"
        return proposals[context["transcript"]], "active"

    propose_with(monkeypatch, interpret)
    tokens = {"draft_id": draft["id"], "expected_version": draft["version"]}
    updated = turn(worker, "isko tees kar dijiye", voice_input="wispr", **tokens).json()
    assert updated["draft"]["id"] == draft["id"]
    assert updated["draft"]["fields"]["quantity"] == 30
    assert updated["draft"]["fields"]["rate_paise"] == 8000
    assert updated["confirmation_required"]
    assert turn(worker, "isko tees kar dijiye", **tokens).status_code == 409
    fixed = turn(worker, "Please change this draft to 31 pieces", draft_id=draft["id"], expected_version=updated["draft"]["version"]).json()
    assert fixed["draft"]["fields"]["quantity"] == 31 and fixed["confirmation_required"]
    assert worker.get("/batches/B205").status_code == 404

    changed = turn(contractor, "change the reason to tears", review_id=original["id"]).json()["review"]
    assert changed["id"] != original["id"]
    assert "19" in changed["guidance"]["details"]["en"]
    assert "tears" in changed["guidance"]["details"]["en"]
    assert turn(contractor, "change the reason to tears", review_id=original["id"]).status_code == 409
    assert turn(contractor, "haan", review_id=original["id"]).status_code == 409
    assert worker.get("/batches/A104").json()["settlement_pending"] is None
    assert turn(contractor, "haan", review_id=changed["id"]).json()["batch"]["settlement_pending"] == "return"
    assert worker.get("/batches/S001/timeline").status_code == 200
