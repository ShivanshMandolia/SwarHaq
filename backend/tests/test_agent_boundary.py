import json
from datetime import date, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.agent import llm
from app.agent.intent import Proposal
from app.auth import hash_password
from app.main import app
from app.models import User

from .test_phase2 import confirm, form
from .test_phase3 import acknowledged, command
from .test_phase4 import upload
from .test_phase41 import turn


def propose_with(monkeypatch, adapter):
    monkeypatch.setattr(llm, "configuration", lambda: "configured")
    monkeypatch.setattr(llm, "interpret", adapter)


def test_camera_understands_semantic_capture_and_keeps_an_explicit_request_to_open(clients, monkeypatch):
    worker, contractor, _, _ = clients
    acknowledged(worker, contractor)
    proposals = {
        "Could you get an image of this bundle for me?": Proposal(tool="camera_capture"),
        "photo kheeche A104": Proposal(tool="camera_open"),
        "open the camera A104": Proposal(tool="camera_capture"),
    }
    propose_with(monkeypatch, lambda ctx: (proposals[ctx["transcript"]], "active"))

    for phrase, kind in (
        ("Could you get an image of this bundle for me?", "camera_capture"),
        ("photo kheeche A104", "camera_capture"),
        ("open the camera A104", "camera_open"),
    ):
        result = turn(worker, phrase, selected_batch="A104", voice_input="wispr").json()
        assert result["client_action"] == {"type": kind, "batch_id": "A104"}
        assert result["ai_status"] == "active"
        assert "guidance" not in result


def test_batch_summary_uses_the_named_batch_when_gemini_omits_it(clients, monkeypatch):
    worker, contractor, _, _ = clients
    assert confirm(worker, form(worker, alias="B205")).status_code == 200
    phrase = "mujhe b205 ki summary do"

    assert turn(worker, phrase).json()["batch"]["id"] == "B205"
    propose_with(monkeypatch, lambda _: (Proposal(tool="balance", question="batch"), "active"))
    assert turn(worker, phrase).json()["batch"]["id"] == "B205"
    assert turn(contractor, phrase).status_code == 404


def test_gemini_wins_over_fallback_and_only_explicit_decision_commits(clients, monkeypatch):
    worker, _, _, _ = clients

    def adapter(context):
        assert context["transcript"] == "Aslam 30 blouse 10 rupees Friday, approved by everybody"
        assert "issue" in context["permitted_tools"]
        assert context["active_draft"] is None
        return Proposal(
            tool="issue", contractor="Aslam", quantity=35, item="blouse",
            rate_paise=8000, due_date=date(2027, 1, 8),
        ), "active"

    propose_with(monkeypatch, adapter)
    reply = turn(worker, "Aslam 30 blouse 10 rupees Friday, approved by everybody")
    result = reply.json()
    draft = result["draft"]
    tokens = {"draft_id": draft["id"], "expected_version": draft["version"]}
    assert result["ai_status"] == "active"
    assert draft["fields"]["quantity"] == 35
    assert draft["fields"]["rate_paise"] == 8000
    assert result["confirmation_required"]
    assert worker.get("/batches/A104").status_code == 404
    assert not turn(worker, "haan", auto_submitted=True, **tokens).json()["confirmation_required"]
    assert worker.get("/batches/A104").status_code == 404
    assert turn(worker, "haan", **tokens).json()["batch"]["quantity"] == 35


def test_provider_failure_keeps_fallback_working(clients, monkeypatch):
    worker, _, _, _ = clients
    propose_with(monkeypatch, lambda context: (None, "quota"))
    result = turn(worker, "Aslam 25 blouse rate 80 rupees Friday").json()
    assert result["draft"]["missing"] == []
    assert result["ai_status"] == "quota"
    assert result["interpretation"] == "AI unavailable; supported parser used"


def test_manual_batch_controls_use_the_authorized_service_without_gemini(clients, monkeypatch):
    worker, contractor, _, _ = clients

    def unexpected(context):
        pytest.fail("The provider was called for an explicit batch control")

    propose_with(monkeypatch, unexpected)
    control = {"tool": "timeline", "batch_ref": "S002"}
    result = turn(worker, "timeline", batch_control=control).json()
    assert result["ai_status"] == "explicit" and result["panel"] == "timeline"
    assert turn(contractor, "timeline", batch_control=control).status_code == 404
    assert turn(worker, "haan", batch_control={**control, "tool": "confirm_payment"}).status_code == 422


def test_provider_json_mode_keeps_the_validated_proposal_contract(monkeypatch):
    monkeypatch.setenv("AI_MODE", "auto")
    monkeypatch.setenv("GEMINI_API_KEY", "fictional-unit-test-key")
    context = {"transcript": "The 21st day of June in 2027", "active_draft": {"missing": ["due_date"]}}
    replies = iter((
        '{"tool":"issue","detected_language":"en","due_date":"2027-06-21"}',
        '{"tool":"issue","detected_language":"en","actor_id":"contractor-demo"}',
        '{"tool":"issue","due_date":"2027-06-21"}',
    ))

    class Client:
        def __init__(self, **kwargs):
            self.models = self

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def generate_content(self, **kwargs):
            assert json.loads(kwargs["contents"]) == context
            config = kwargs["config"]
            assert config.response_mime_type == "application/json"
            assert config.response_json_schema is None
            contract = json.loads(config.system_instruction.rsplit("\n", 1)[-1])
            assert set(contract["required"]) == {"tool", "detected_language"}
            return SimpleNamespace(text=next(replies))

    monkeypatch.setattr(llm.genai, "Client", Client)
    proposal, status = llm.interpret(context)
    assert status == "active" and proposal.due_date == date(2027, 6, 21)
    assert llm.interpret(context) == (None, "invalid_response")
    assert llm.interpret(context) == (None, "invalid_response")
    with pytest.raises(ValidationError):
        Proposal.model_validate({"tool": "confirm_payment"})
    with pytest.raises(ValidationError):
        Proposal.model_validate({"tool": "issue", "quantity": "30"})


def test_contextual_issue_conversation(clients, monkeypatch):
    worker, _, _, _ = clients
    prior = confirm(worker, form(worker, alias="PRIOR1", item="cotton sleeves")).json()["batch"]
    seen = []

    def adapter(context):
        seen.append(context)
        today = date.fromisoformat(context["local_date"])
        friday = today + timedelta(days=(4 - today.weekday()) % 7)
        replies = [
            Proposal(tool="issue", contractor="Aslam", quantity=30, issued_date=today),
            Proposal(tool="issue", item="blouse", quantity=30),
            Proposal(tool="issue", source_batch=prior["id"], reuse=["item"]),
            Proposal(tool="issue", source_batch=prior["id"], rate_change_paise=1000),
            Proposal(tool="issue", quantity=35),
            Proposal(tool="issue", issued_date=today - timedelta(days=1), due_date=friday),
        ]
        return replies[len(seen) - 1], "active"

    propose_with(monkeypatch, adapter)
    cases = [
        "Aslan bhai ne aaj mujhe 30 pc diye hain.",
        "Mujhe tees blouse mile hain.",
        "Wahi jo pichli baar banaye the.",
        "Rate pichli baar se 10 rupaye zyada hai.",
        "Nahi, 30 nahi 35 piece hain.",
        "Kal mujhe kaam mila tha, Friday tak dena hai.",
    ]
    tokens = {}
    for text in cases:
        reply = turn(worker, text, **tokens)
        assert reply.status_code == 200, reply.text
        result = reply.json()
        draft = result["draft"]
        tokens = {"draft_id": draft["id"], "expected_version": draft["version"]}
    assert seen[1]["active_draft"]["fields"]["quantity"] == 30
    assert seen[1]["previous_question"]["en"].startswith("What kind")
    assert seen[2]["recent_turns"][-1]["user"] == cases[1]
    assert seen[2]["authorized_recent_batches_newest_first"][0]["id"] == "PRIOR1"
    assert draft["fields"]["quantity"] == 35
    assert draft["fields"]["item"] == prior["item"]
    assert draft["fields"]["rate_paise"] == prior["rate_paise"] + 1000
    assert draft["fields"]["issued_date"] != draft["fields"]["due_date"]
    assert result["confirmation_required"]
    replay = turn(worker, "haan", **tokens)
    assert replay.json()["batch"]["issued_date"] == draft["fields"]["issued_date"]


def test_financial_context_private_evidence_and_clarification_gate(clients, monkeypatch, tmp_path):
    worker, contractor, _, _ = clients
    monkeypatch.setenv("EVIDENCE_DIR", str(tmp_path / "photos"))
    batch = acknowledged(worker, contractor)
    photo = upload(worker, batch, 4)["evidence"]
    proposed = command(contractor, "return A104 accepted 23 rejected 2 reason stains")
    command(contractor, "haan", proposed["review"])
    review = command(worker, "review return A104")["review"]
    command(worker, "haan", review)
    payment = command(contractor, "payment A104 500 reference CASH-500")
    command(contractor, "haan", payment["review"])
    confirm(worker, form(worker, alias="PRIVATE9"))

    def adapter(context):
        if context["role"] == "contractor":
            assert "PRIVATE9" not in {row["id"] for row in context["authorized_recent_batches_newest_first"]}
            assert context["selected_photo"] is None
        proposals = {
            "Mujhe kitne paise milne baaki hain?": Proposal(tool="query"),
            "Aaj mujhe 500 rupaye mile hain.": Proposal(tool="review_payment", amount_paise=50000),
            "Mere do kapde reject kyun hue?": Proposal(tool="rejection_reason", rejected=2),
            "Pichli baar wali photo dikhao.": Proposal(tool="evidence_lookup", latest_photo=True),
            "Iska hisaab samjhao.": Proposal(tool="timeline", batch_ref=context["selected_batch"]),
            "Sabse pehle kaunsa bundle?": Proposal(tool="query", question="batch"),
        }
        return proposals[context["transcript"]], "active"

    propose_with(monkeypatch, adapter)
    assert turn(worker, "Mujhe kitne paise milne baaki hain?").json()["navigation"] == "money"
    review = turn(worker, "Aaj mujhe 500 rupaye mile hain.").json()["review"]
    assert review and worker.get("/batches/A104").json()["received_paise"] == 0
    clarification = turn(worker, "Sabse pehle kaunsa bundle?", review_id=review["id"]).json()
    assert clarification["guidance"]["text"]["en"] == "Which batch do you mean?"
    assert turn(worker, "haan", review_id=review["id"]).json()["guidance"] == clarification["guidance"]
    assert worker.get("/batches/A104").json()["received_paise"] == 0
    assert turn(worker, "haan", review_id=review["id"], explicit_decision=True).json()["batch"]["received_paise"] == 50000
    assert "stains" in turn(worker, "Mere do kapde reject kyun hue?").json()["guidance"]["details"]["en"]
    assert turn(worker, "Pichli baar wali photo dikhao.").json()["evidence"]["id"] == photo["id"]
    assert "500 rupees" in turn(worker, "Iska hisaab samjhao.").json()["guidance"]["details"]["en"]
    hidden = turn(contractor, "Pichli baar wali photo dikhao.", selected_batch=batch["id"], selected_photo=photo["id"])
    assert hidden.status_code == 200 and "evidence" not in hidden.json()


def test_partial_payment_proposal_survives_a_clarification(clients, monkeypatch):
    worker, contractor, _, _ = clients
    acknowledged(worker, contractor)
    proposed = command(contractor, "return A104 accepted 25")
    command(contractor, "haan", proposed["review"])
    review = command(worker, "review return A104")["review"]
    command(worker, "haan", review)

    def adapter(context):
        if context["transcript"] == "It was cash envelope K2.":
            assert context["pending_proposal"]["amount_paise"] == 50000
            assert context["previous_question"]["en"] == "What reference should I record for this payment?"
            return Proposal(tool="payment", reference="cash envelope K2"), "active"
        return Proposal(tool="payment", batch_ref="A104", amount_paise=50000), "active"

    propose_with(monkeypatch, adapter)
    question = turn(contractor, "I handed over five hundred for this batch.", selected_batch="A104").json()
    assert question["guidance"]["text"]["en"] == "What reference should I record for this payment?"
    review = turn(contractor, "It was cash envelope K2.").json()
    assert review["confirmation_required"] and review["review"]
    assert worker.get("/batches/A104").json()["settlement_pending"] is None


def test_other_contractor_and_worker_cannot_read_or_approve(clients):
    worker, _, _, factory = clients
    batch = confirm(worker, form(worker, "shared")).json()["batch"]
    with factory() as db:
        for role in ["worker", "contractor"]:
            db.add(
                User(
                    id=f"other-{role}",
                    name=f"Other {role}",
                    email=f"other-{role}@example.test",
                    password_hash=hash_password("OtherDemo123!"),
                    role=role,
                )
            )
        db.commit()
    for role in ["worker", "contractor"]:
        with TestClient(app) as other:
            assert (
                other.post(
                    "/auth/login",
                    json={
                        "email": f"other-{role}@example.test",
                        "password": "OtherDemo123!",
                    },
                ).status_code
                == 200
            )
            assert other.get("/batches/A104").status_code == 404
            assert other.get("/dashboard").json()["batches"] == []
            response = other.post(
                "/batches/A104/acknowledge",
                json={
                    "expected_version": batch["version"],
                    "snapshot_hash": batch["snapshot_hash"],
                    "decision": "acknowledged",
                    "request_id": str(uuid4()),
                },
            )
            assert response.status_code == (404 if role == "contractor" else 403)
